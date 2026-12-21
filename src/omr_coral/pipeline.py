"""High-level steps shared by the CLI commands.

    recognize: pages -> image variants -> every engine on every variant
    validate:  readings -> vote -> rules -> 4-voice MusicXML + report
"""

from __future__ import annotations

import copy
import json
import re
from fractions import Fraction
import shutil
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime
from pathlib import Path

from .engines import get_engine
from .model.digital import to_two_staves
from .model.export import to_music21
from .model.layout import read_audiveris_layout
from .model.lyrics_fix import fix_ocr_lyrics, merge_elisions, split_glued_syllables, lower_ocr_capitals
from .model.lyrics_text import apply_lyrics_text, read_lyrics_file
from .model.structure import apply_signatures, apply_structure
from .model.verses import expand_verses, merge_split_measures
from .model.merge import merge_pages
from .model import corrections
from .model.issues import Issue
from .model.repeats import drop_echo_lines, performance_order, split_part_lines
from .model.score import build_choral_score
from .output.report import write_report
from .preprocess.pages import extract_pages
from .preprocess.variants import make_variants
from .rules import run_rules
from .synthesis.refine import refine
from .voting.vote import Candidate, _fix_endings as fix_endings, vote

RESULT_STEM = "resultado"
LYRICS_FILE = "letra.txt"
NAMES_FILE = "voces.json"  # the names the user gave the voices of this hymn («Primer tenor»…)
TITLE_FILE = "titulo.txt"  # name chosen by the user (overrides the title read from the image)


def _safe_name(name: str) -> str:
    # a title ending in a period («Vive.») would give «Vive..musicxml»; Windows drops trailing dots too
    return "".join(c for c in name if c not in '<>:"/\\|?*').strip().rstrip(". ") or "resultado"


# --------------------------------------------------------------------------- recognition


def recognize(src: Path, cfg: dict, runs_dir: Path, lyrics_path: str | None = None,
              title: str | None = None, progress=None) -> Path:
    """Read `src` with every engine on every image variant.

    progress(message, fraction): optional callback for a GUI; fraction in 0..0.9 (validation is the rest).
    """
    def say(msg: str, frac: float | None = None) -> None:
        print(msg)
        if progress:
            progress(msg.strip(), frac)

    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    run_dir = runs_dir / f"{_safe_name(title) if title else src.stem}_{stamp}"
    say(f"Carpeta de trabajo: {run_dir}", 0.0)

    pages = extract_pages(src, run_dir / "pages", dpi=cfg["preprocess"]["dpi"])
    if title:
        (run_dir / TITLE_FILE).write_text(title.strip(), encoding="utf-8")
    lyrics = Path(lyrics_path) if lyrics_path else src.with_suffix(".txt")
    if lyrics.is_file():
        shutil.copyfile(lyrics, run_dir / LYRICS_FILE)
        say(f"Letra tomada de {lyrics}")
    say(f"{len(pages)} página(s) a {cfg['preprocess']['dpi']} dpi", 0.03)

    # image variants: {variant: [page paths in order]}
    names = cfg["preprocess"].get("variants") or ["original"]
    if "original" not in names:
        names = ["original", *names]
    variants: dict[str, list[Path]] = {}
    for page in pages:
        for name, path in make_variants(page, run_dir / "variants", names,
                                        cfg["preprocess"].get("target_interline", 22)).items():
            variants.setdefault(name, []).append(path)
    # a variant is usable only if it exists for every page
    variants = {n: ps for n, ps in variants.items() if len(ps) == len(pages)}
    say(f"Variantes de imagen: {', '.join(variants)}", 0.08)

    engines = cfg["recognition"]["engines"]
    for name in engines:  # install missing engines before starting parallel work
        say(f"Preparando {name}...", 0.1)
        get_engine(name, cfg).ensure()

    jobs = [(e, v) for v in variants for e in engines]
    say(f"Leyendo: {len(jobs)} lecturas ({len(engines)} motor(es) × {len(variants)} variante(s))...", 0.12)
    summary = {"input": str(src), "pages": [p.name for p in pages], "readings": []}
    t0 = time.time()

    def run(job):
        engine_name, variant = job
        out_dir = run_dir / "engines" / engine_name / variant
        res = get_engine(engine_name, cfg).recognize(variants[variant], out_dir)
        if res.musicxml:
            try:
                merge_pages(res.musicxml, out_dir / RESULT_STEM)
            except Exception as e:  # noqa: BLE001  (one reading that cannot be joined must not stop the rest)
                res.ok, res.error = False, f"no se pudieron unir las páginas: {e!r}"[:300]
        return job, res

    with ThreadPoolExecutor(max_workers=max(1, int(cfg["tools"].get("parallel_jobs", 2)))) as pool:
        futures = [pool.submit(run, j) for j in jobs]
        for done, fut in enumerate(as_completed(futures), start=1):
            (engine_name, variant), res = fut.result()
            status = "OK" if res.ok else f"FALLÓ ({res.error})"
            say(f"  [{done}/{len(jobs)}] {engine_name} / {variant}: {status}  ({time.time() - t0:.0f} s)",
                0.12 + 0.78 * done / len(jobs))
            summary["readings"].append({"engine": engine_name, "variant": variant, "ok": res.ok,
                                        "error": res.error, "warnings": res.warnings})

    (run_dir / "summary.json").write_text(json.dumps(summary, indent=2, ensure_ascii=False), encoding="utf-8")
    if not any(r["ok"] for r in summary["readings"]):
        raise RuntimeError("Ningún motor pudo leer la partitura.")
    return run_dir


# --------------------------------------------------------------------------- readings


def _reading_file(d: Path) -> Path | None:
    for stem in (RESULT_STEM, "book"):  # "book": runs made before voting existed
        for ext in (".mxl", ".musicxml", ".xml"):
            if (d / f"{stem}{ext}").exists():
                return d / f"{stem}{ext}"
    return None


def _spanish_lyrics(cfg: dict) -> bool:
    langs = (cfg.get("recognition", {}).get("lyrics_languages") or "spa").split("+")
    return langs[0] == "spa"


def load_candidates(run_dir: Path, cfg: dict) -> list[Candidate]:
    weights = cfg.get("voting", {}).get("weights", {})
    cands = []
    # how many staves a system has, as Audiveris saw it (homr sometimes reads a 4-staff open score
    # as pairs of 2-staff systems: «Paz es la voz»)
    seen = [len(st.staves) for d in (run_dir / "engines" / "audiveris").glob("*")
            if (d / "book.omr").exists() for st in (_safe_layout(d / "book.omr") or [])]
    staves = max(set(seen), key=seen.count) if seen else 0
    for engine_dir in sorted((run_dir / "engines").glob("*")):
        for vdir in sorted(engine_dir.glob("*")):
            xml = _reading_file(vdir)
            if not xml:
                continue
            omr = vdir / "book.omr"
            layout = read_audiveris_layout(omr) if omr.exists() else None
            try:
                cs = build_choral_score(xml, layout, staves_per_system=0 if layout else staves)
                fix_ocr_lyrics(cs, spanish=_spanish_lyrics(cfg))
                if _spanish_lyrics(cfg):
                    split_glued_syllables(cs)
                    lower_ocr_capitals(cs)
            except Exception as e:  # noqa: BLE001  (a broken reading must not stop the vote)
                print(f"  Lectura {engine_dir.name}/{vdir.name} descartada: {e}")
                continue
            image_dir = run_dir / "variants" / vdir.name
            if not image_dir.exists():
                image_dir = run_dir / "pages"
            cands.append(Candidate(engine_dir.name, vdir.name, cs, image_dir,
                                   float(weights.get(engine_dir.name, 1.0))))
    _split_glued_pickup(cands)
    eight, old = _octave_clef_in_image(run_dir)
    men_names = _men_only_parts(run_dir)
    _old_tenor_clef(cands, forced=old or (men_names and _treble_sometimes(cands)))
    _octave_treble_clef(cands, set(cfg.get("voting", {}).get("marks_engines", ["audiveris"])),
                        forced=eight or old or men_names)
    return _drop_broken_systems(cands, staves)


def _octave_clef_in_image(run_dir: Path) -> tuple[bool, bool]:
    """(a small «8» under the upper staff's treble clef, the old two-bar tenor clef), from the page
    images (synthesis/clef8.py): the engines miss both; the upper voices sing an octave lower."""
    try:
        from .ocr.lyrics_ocr import _layout
        from .synthesis.clef8 import octave_eight, old_tenor_clef

        found = _layout(run_dir)
        if not found:
            return False, False
        eight = bool(octave_eight(*found))
        return eight, (not eight and bool(old_tenor_clef(*found)))
    except Exception:  # noqa: BLE001  (an image that cannot be read changes nothing)
        return False, False


_UPPER_MALE = re.compile(r"ten|lead|^\s*1\s*(&amp;|&|y)\s*2|^t\.?\s*(1|2|i)", re.I)
_FEMALE_PART = re.compile(r"sop|alto|contr|mujer|dama|^s\.?$|^a\.?$", re.I)


def _men_only_parts(run_dir: Path) -> bool:
    """The part names Audiveris read at the left of the systems are all men's voices, and the FIRST
    one (the upper staff) is a tenor («Tenor I, Tenor II, Baritone, Bass», «1 & 2 Tenor / Bar. y Bajo»,
    «Lead / Bass»): men sing a treble staff an octave lower, printed with a small 8 below the clef that
    both engines often miss, more so in open scores of four staves (6 of 70 men's hymns of the batch
    came out an octave high). A hymnal that only names its lower staff «Tenor / Bajo» does not count."""
    import zipfile

    names, firsts = set(), []
    for f in (run_dir / "engines" / "audiveris").glob("*/*.mxl"):
        try:
            with zipfile.ZipFile(f) as z:
                for n in z.namelist():
                    if n.endswith(".xml") and not n.startswith("META"):
                        found = [x.strip() for x in re.findall(r"<part-name>([^<]*)",
                                                              z.read(n).decode("utf-8", "replace"))]
                        found = [x for x in found if x]
                        names |= set(found)
                        if found:
                            firsts.append(found[0])
        except Exception:  # noqa: BLE001
            continue
    upper = sum(1 for x in firsts if _UPPER_MALE.search(x))
    return (bool(firsts) and upper > len(firsts) / 2
            and not any(_FEMALE_PART.search(n) for n in names))


def quick_men(run_dir: Path) -> bool:
    """Whether a hymn is for men's voices without voting again: hombres.txt (written by every validation
    since 2026-12-12) or the part names Audiveris read. (Counting Audiveris' treble-8 clefs was tried and
    dropped: it called «Castillo fuerte» a men's hymn and missed «Lluvias de gracia».)"""
    return (run_dir / MEN_FILE).exists() or _men_only_parts(run_dir)


def _split_glued_pickup(cands: list[Candidate]) -> None:
    """homr may miss the barline after the pickup and read it with the first measure as one measure
    longer than the bar («Al Rey adorad»: mi | do♯ mi mi in 3/4 read as one 4-beat measure); being the
    reference (most readings agree on the count), measure 1 was lost. When Audiveris' readings agree on
    a pickup of length L and a reading's first measure lasts the bar plus L, it is split in two."""
    from fractions import Fraction

    from .model.score import Event

    pick = [c.score.measures[0].duration for c in cands if c.engine == "audiveris" and c.score.measures
            and c.score.measures[0].pickup]
    if len(pick) < 2 or len(set(pick)) != 1:
        return
    L = pick[0]
    for c in cands:
        ms = c.score.measures
        if not ms or ms[0].pickup:
            continue
        m0 = ms[0]
        end = max((e.end for evs in m0.voices.values() for e in evs if not e.filled and not e.is_rest), default=0)
        if end != m0.bar_length + L:
            continue
        first, second = copy.deepcopy(m0), m0
        for v, evs in m0.voices.items():
            first.voices[v] = [copy.deepcopy(e) for e in evs if e.offset < L] or [Event(Fraction(0), L)]
            rest = [copy.deepcopy(e) for e in evs if e.offset >= L]
            for e in rest:
                e.offset -= L
            second.voices[v] = rest or [Event(Fraction(0), m0.bar_length)]
        first.pickup, first.duration = True, L
        second.duration = second.bar_length
        ms.insert(0, first)
        for k, m in enumerate(ms):
            m.index = k
            m.number = k
        for i in c.issues:
            if i.measure is not None:
                i.measure += 1


def _old_tenor_clef(cands: list[Candidate], forced: bool = False) -> None:
    """Men's quartet hymnals (Simmonds, «Para cuartetos varoniles») print the upper staff in an old
    tenor clef (two short bars) that no engine knows: each reading takes it for a G, F or C clef
    («El mundo no es mi hogar»). In an ordinary hymn every reading agrees on the upper clef; when
    some readings see G and others F or C over an F-clef lower staff, it is that clef: a treble
    clef an octave down. The readings that saw G get the octave (as G8vb); the upper voices of the
    others are wrong by a sixth or so and are ruled out of the vote (their words still count)."""
    def upper(m):
        return m.staves[0] if len(m.staves) == 2 and m.staves[1].clef == "F" else None

    per_cand = []
    for c in cands:
        clefs = [st.clef for m in c.score.measures for st in [upper(m)] if st is not None]
        if clefs:
            per_cand.append((c, max(set(clefs), key=clefs.count)))
    seen = {clef for _, clef in per_cand}
    g_like = [c for c, clef in per_cand if clef in ("G", "G8vb")]
    odd = [c for c, clef in per_cand if clef in ("F", "C")]
    # forced: the image shows that clef (synthesis/clef8.py), even when every reading took it for G
    if not forced and not (g_like and odd and len(g_like) >= 2 and seen <= {"G", "G8vb", "F", "C"}):
        return
    from music21 import pitch as m21pitch

    for c in cands:   # any upper staff read as a plain G, in any reading
        for m in c.score.measures:
            st = upper(m)
            if st is None or st.clef != "G":
                continue
            st.clef = "G8vb"
            clefs = (m.geometry or {}).get("clefs")
            if clefs and clefs[0] == "G":
                clefs[0] = "G8vb"
            for v in ("soprano", "alto"):
                for e in m.voices.get(v, []):
                    if e.pitch:
                        p = m21pitch.Pitch(e.pitch)
                        p.octave -= 1
                        e.pitch = p.nameWithOctave
                        if e.midi is not None:
                            e.midi -= 12
    for c in cands:   # measure by measure: a reading may see G on one system and F on the next
        for j, m in enumerate(c.score.measures):
            st = upper(m)
            if st is None or st.clef not in ("F", "C"):
                continue
            if forced:
                # the image says it is the tenor clef: the notes are where they are on the staff; read
                # them again as a treble clef an octave down (every reading may have taken it for F:
                # «Si Jesús va conmigo»)
                _reread_as_octave_treble(m, st)
            else:
                for v in ("soprano", "alto"):
                    c.issues.append(Issue("rango", "error", "Clave antigua de tenor leída como otra clave.", j, v))


def _treble_sometimes(cands: list[Candidate]) -> bool:
    """The upper staff over an F-clef lower staff is mostly read as an F clef, but two readings or more see
    a treble clef there now and then: a men's clef the engines do not know («Dame la fe»: the «V» of a
    jazz music font, read as F; its notes came out a sixth low). A hymn that really prints both staves in
    the F clef is never read as treble."""
    def upper(m):
        return m.staves[0].clef if len(m.staves) == 2 and m.staves[1].clef == "F" else None

    some_g, total, f = 0, 0, 0
    for c in cands:
        clefs = [x for x in (upper(m) for m in c.score.measures) if x]
        total += len(clefs)
        f += clefs.count("F")
        some_g += any(x in ("G", "G8vb") for x in clefs)
    return some_g >= 2 and total > 0 and f > total / 2


# how many staff steps a note moves when its staff is read as an octave treble clef instead (the
# middle line is d3 in the F clef, c4 in the alto C clef, b3 in the octave treble clef)
_TO_G8VB_STEPS = {"F": 5, "C": -1}


def _reread_as_octave_treble(m, st) -> None:
    from music21 import key as m21key, pitch as m21pitch

    from .model.corrections import _set_pitch

    shift = _TO_G8VB_STEPS[st.clef]
    ks = m21key.KeySignature(m.key_fifths)
    for v in ("soprano", "alto"):
        for e in m.voices.get(v, []):
            if not e.pitch:
                continue
            p = m21pitch.Pitch(e.pitch)
            in_key = ks.accidentalByStep(p.step)
            own = (float(p.accidental.alter) if p.accidental else 0.0) != (float(in_key.alter) if in_key else 0.0)
            steps = "CDEFGAB"
            idx = p.octave * 7 + steps.index(p.step) + shift
            step, octave = steps[idx % 7], idx // 7
            acc = ks.accidentalByStep(step)
            q = m21pitch.Pitch(step + str(octave))
            if acc is not None and not own:
                q.accidental = m21pitch.Accidental(acc.alter)
            _set_pitch(e, q)
    st.clef = "G8vb"
    clefs = (m.geometry or {}).get("clefs")
    if clefs and clefs[0] in ("F", "C"):
        clefs[0] = "G8vb"   # where analysis by synthesis expects the heads


def _drop_broken_systems(cands: list[Candidate], staves: int) -> list[Candidate]:
    """An open score (a staff per voice, as Audiveris saw it) that homr cut into loose 1- and
    2-staff systems («Paz es la voz»: 118-126 measures where there are 71, voices crossed): those
    readings would vote wrong voices, so they are left out when Audiveris' readings agree."""
    if staves < 4:
        return cands
    counts = sorted(len(c.score.measures) for c in cands if c.engine == "audiveris")
    if len(counts) < 2:
        return cands
    ref = counts[len(counts) // 2]
    keep = [c for c in cands if c.engine == "audiveris" or len(c.score.measures) <= 1.25 * ref]
    for c in cands:
        if c not in keep:
            print(f"  Lectura {c.engine}/{c.variant} descartada: partió los sistemas de {staves} pentagramas "
                  f"({len(c.score.measures)} compases donde Audiveris ve {ref}).")
    return keep


def _safe_layout(omr: Path):
    try:
        return read_audiveris_layout(omr)
    except Exception:  # noqa: BLE001
        return None


def _octave_treble_clef(cands: list[Candidate], clef_engines: set, forced: bool = False) -> None:
    """Men's quartets print the upper staff in a treble clef with a small 8 below (an octave
    lower). homr never sees the 8 and Audiveris misses it on some systems; a piece does not
    change that clef from one system to the next. When most of the upper staves Audiveris read
    have it, every upper staff read as a plain treble clef goes down an octave."""
    def upper_staves(m):
        """The staves of the upper voices with the voices each one carries: one staff for both
        (a hymnal's two staves, or an upper solo), or one staff per voice (an open score of four
        staves: «Venid a mí los tristes»)."""
        if len(m.staves) == 2 or (len(m.staves) == 1 and m.solo == "upper"):
            return [(0, m.staves[0], ("soprano", "alto"))]
        if len(m.staves) == 4:
            return [(0, m.staves[0], ("soprano",)), (1, m.staves[1], ("alto",))]
        return []

    seen = [st.clef for c in cands if c.engine in clef_engines for m in c.score.measures
            for _, st, _ in upper_staves(m) if st.clef in ("G", "G8vb")]
    # forced: the image shows the «8» under the clef that the engines missed («Tengo un amigo»)
    if not forced and (not seen or seen.count("G8vb") <= len(seen) / 2):
        return
    from music21 import pitch as m21pitch

    for c in cands:
        for m in c.score.measures:
            for k, st, voices in upper_staves(m):
                if st.clef != "G":
                    continue
                st.clef = "G8vb"
                clefs = (m.geometry or {}).get("clefs")
                if clefs and len(clefs) > k and clefs[k] == "G":
                    clefs[k] = "G8vb"  # where analysis by synthesis expects the heads
                for v in voices:
                    for e in m.voices.get(v, []):
                        if e.pitch:
                            p = m21pitch.Pitch(e.pitch)
                            p.octave -= 1
                            e.pitch = p.nameWithOctave
                            if e.midi is not None:
                                e.midi -= 12


# --------------------------------------------------------------------------- validation


def _write_xml(score, path: Path) -> None:
    """music21 re-makes the notation when writing and sometimes trips on what it made itself
    (MeterException «cannot access qLenPos», a measure «already found in this Stream»): the score is
    complete, so it is written as it is rather than lose the hymn («Si a Cristo buscas»)."""
    try:
        score.write("musicxml", fp=str(path))
    except Exception:  # noqa: BLE001
        score.write("musicxml", fp=str(path), makeNotation=False)


def final_file(run_dir: Path) -> Path | None:
    marker = run_dir / "final.txt"
    if marker.exists():
        p = run_dir / marker.read_text(encoding="utf-8").strip()
        return p if p.exists() else None
    return None


_STEP_ES = {"C": "do", "D": "re", "E": "mi", "F": "fa", "G": "sol", "A": "la", "B": "si"}
_DUR_ES = {4: "redonda", 3: "blanca con puntillo", 2: "blanca", 1.5: "negra con puntillo", 1: "negra",
           0.75: "corchea con puntillo", 0.5: "corchea", 0.25: "semicorchea", 0.125: "fusa"}
_DUR_ES_FRAC = {Fraction(1, 3): "corchea de tresillo", Fraction(2, 3): "negra de tresillo",
                Fraction(1, 6): "semicorchea de tresillo", Fraction(4, 3): "blanca de tresillo"}


def _describe(events) -> str:
    """'la4 blanca con puntillo, ligada a la siguiente · silencio de negra' (so that versions that
    only differ in a tie or a duration can be told apart)."""
    parts = []
    for e in events:
        if e.filled:
            continue
        dur = _DUR_ES_FRAC.get(Fraction(e.duration)) or _DUR_ES.get(float(e.duration), f"{float(e.duration):g} tiempos")
        if e.is_rest:
            parts.append(f"silencio de {dur}")
            continue
        name = _STEP_ES.get(e.pitch[0], e.pitch[0]) + e.pitch[1:].replace("#", "♯").replace("-", "♭")
        tie = {"start": ", ligada a la siguiente", "stop": ", viene ligada", "continue": ", ligada"}.get(e.tie, "")
        parts.append(f"{name} {dur}{tie}")
    return " · ".join(parts) or "solo silencio"


def _write_versions(run_dir: Path, voted, doubtful: list[int], cfg: dict, edits: dict | None = None) -> None:
    """For the review window: in each doubtful measure, every version the readings gave of each
    disputed voice, drawn on its own staff, with how many readings saw it."""
    from .model.score import VOICES
    from .output.render import render_voice_svg

    names = cfg["output"]["parts"]
    out = []
    for k in doubtful:
        m = voted.measures[k]
        voices = {}
        for v in VOICES:
            alts = m.alternatives.get(v, []) or [{"events": m.voices.get(v, []), "weight": 1, "sources": []}]
            if not any(not e.is_rest for a in alts for e in a["events"]):
                continue  # this voice rests: nothing to choose or fix
            current = corrections.version_key(m.voices.get(v, []))
            options = []
            fixed = ((edits or {}).get(str(m.index)) or {}).get(v)
            if fixed:  # the user fixed pitches by hand: that is what stands now
                try:
                    svg = render_voice_svg(m, v, m.voices.get(v, []), cfg)
                except Exception:  # noqa: BLE001
                    svg = None
                options.append({"key": current, "votes": 0, "total": 0, "readings": [], "svg": svg,
                                "chosen": True, "edited": True, "edits": fixed,
                                "desc": _describe(m.voices.get(v, [])), "events": _events_json(m.voices.get(v, []))})
            for a in sorted(alts, key=lambda a: -a["weight"]):
                try:
                    svg = render_voice_svg(m, v, a["events"], cfg)
                except Exception:  # noqa: BLE001  (a version that cannot be drawn is still selectable)
                    svg = None
                vk = corrections.version_key(a["events"])
                options.append({"key": vk, "votes": a["weight"], "total": sum(x["weight"] for x in alts),
                                "readings": a["sources"], "svg": svg, "chosen": vk == current and not fixed,
                                "base": bool(fixed) and a.get("chosen", False),
                                "desc": _describe(a["events"]), "events": _events_json(a["events"])})
            voices[v] = {"name": names[v]["name"], "options": options}
        if voices:
            out.append({"index": m.index, "label": m.label, "crop": f"report/img/m{m.index:03d}.png",
                        "voices": voices})
    (run_dir / "versiones.json").write_text(json.dumps(out, ensure_ascii=False), encoding="utf-8")


def _events_json(events) -> list[dict]:
    return [{"offset": str(e.offset), "duration": str(e.duration), "pitch": e.pitch, "tie": e.tie,
             "filled": e.filled, "slur": e.slur_cont} for e in events]


def _write_notes(run_dir: Path, voted) -> None:
    """Every measure as it stands (for «Ir al compás…» and the note editor of the window)."""
    from .model.score import VOICES

    from .model.score import lyric_voice

    def vwords(m, v) -> dict:
        out: dict = {}
        for e in m.voices.get(v, []):
            for n, (text, syl) in sorted(e.lyrics.items()):
                out.setdefault(str(n), []).append([str(e.offset), text, syl])
        return out

    def words(m) -> dict:
        out: dict = {}
        for e in m.voices.get(lyric_voice(m), []):
            for n, (text, syl) in sorted(e.lyrics.items()):
                out.setdefault(str(n), []).append([str(e.offset), text, syl])
        return out

    out = [{"index": m.index, "label": m.label, "number": m.number, "time": list(m.time),
            "key": m.key_fifths, "pickup": m.pickup, "bar_length": str(m.bar_length),
            "duration": str(m.duration), "crop": f"report/img/m{m.index:03d}.png",
            "voices": {v: _events_json(m.voices.get(v, [])) for v in VOICES},
            "words": words(m), "lyric_voice": lyric_voice(m), "own_words": m.own_words,
            "vwords": {v: vwords(m, v) for v in VOICES}} for m in voted.measures]
    (run_dir / "notas.json").write_text(json.dumps(out, ensure_ascii=False), encoding="utf-8")


MEN_FILE = "hombres.txt"   # the hymn is for men's voices (upper staff with the «8» below the clef)
MEN_NAMES = {"soprano": "Primer tenor", "alto": "Segundo tenor", "tenor": "Barítono", "bass": "Bajo"}


def _men_score(cs) -> bool:
    """Most upper staves are a treble clef with the 8 below (men's quartet, TTBB)."""
    clefs = [m.staves[0].clef for m in cs.measures if m.staves and len(m.staves) in (2, 4)]
    return bool(clefs) and sum(c == "G8vb" for c in clefs) > len(clefs) / 2


def voice_names(run_dir: Path, cfg: dict) -> dict:
    """{voice: name} for this hymn: the configured names (Primer tenor, Segundo tenor… when it is for men's
    voices), or the ones the user gave it."""
    names = {v: p["name"] for v, p in cfg["output"]["parts"].items()}
    if (run_dir / MEN_FILE).exists():
        names.update({v: n for v, n in MEN_NAMES.items() if v in names})
    plan = _ensemble(run_dir)
    if plan:   # completed for a duet, trio or quartet: its parts' names
        names.update(dict(zip(plan["slots"], plan["names"])))
    f = run_dir / NAMES_FILE
    if f.exists():
        try:
            mine = json.loads(f.read_text(encoding="utf-8"))
            names.update({v: str(n).strip() for v, n in mine.items() if v in names and str(n).strip()})
        except (OSError, ValueError):
            pass
    return names


def cfg_for(run_dir: Path, cfg: dict) -> dict:
    """The configuration with this hymn's voice names (the parts of every file it writes)."""
    import copy

    out = copy.deepcopy(cfg)
    for v, n in voice_names(run_dir, cfg).items():
        out["output"]["parts"][v]["name"] = n
    plan = _ensemble(run_dir)
    if plan:   # a duet or trio leaves parts out; women's voices all in treble clef
        for v in out["output"]["parts"]:
            if v in plan["slots"]:
                out["output"]["parts"][v]["clef"] = plan["clefs"][plan["slots"].index(v)]
            else:
                out["output"]["parts"][v]["skip"] = True
    elif (run_dir / MEN_FILE).exists():   # tenors read in a treble clef with the 8 below, as printed
        for v in ("soprano", "alto"):
            if out["output"]["parts"].get(v, {}).get("clef") == "G":
                out["output"]["parts"][v]["clef"] = "G8vb"
    return out


def _ensemble(run_dir: Path) -> dict | None:
    """The ensemble chosen in «Completar las voces» (coro, duo_f… see fill_voices.ENSEMBLES), or None."""
    from .model.fill_voices import ENSEMBLES

    p = run_dir / "correcciones.json"
    if not p.exists():
        return None
    try:
        fill = json.loads(p.read_text(encoding="utf-8")).get("fill") or {}
    except (OSError, ValueError):
        return None
    return ENSEMBLES.get(fill.get("group") or "") if fill.get("voices") or fill.get("pending") else None


def _men_for(men: bool, fill: dict) -> bool:
    """Whether the hymn is for men's voices: the ensemble chosen in «Completar las voces» wins; voices
    Coralis completed in men's ranges (a low tune) count too; else what the score shows."""
    from .model.fill_voices import ENSEMBLES

    plan = ENSEMBLES.get(fill.get("group") or "")
    if plan:
        return plan["men"]
    return bool(men or (fill.get("voices") and fill.get("men")))


def _set_men(run_dir: Path, men: bool) -> bool:
    """Writes or removes hombres.txt; returns whether it changed."""
    if men == (run_dir / MEN_FILE).exists():
        return False
    if men:
        (run_dir / MEN_FILE).write_text("Himno para voces de hombre (clave de sol con 8).\n", encoding="utf-8")
    else:
        (run_dir / MEN_FILE).unlink()
    return True


def _arrange(cs, plan: dict) -> list[str]:
    """For a duet, trio or quartet chosen in «Completar las voces»: the tune goes to the top part of the
    ensemble (a men's solo read in the baritone line → «Tenor»), and the parts the ensemble leaves out are
    emptied. Returns the voices changed here (saved with the new ones, given back by «Quitar»)."""
    from fractions import Fraction

    from .model.score import VOICES, Event

    def sings(v):
        return any(e.midi for m in cs.measures for e in m.voices.get(v, []))

    changed = []
    top = next((v for v in VOICES if sings(v)), None)
    first = plan["slots"][0]
    if top and top != first and not sings(first):
        for m in cs.measures:
            m.voices[first], m.voices[top] = m.voices.get(top, []), []
        changed += [first, top]
    for v in VOICES:
        if v not in plan["slots"] and sings(v):
            for m in cs.measures:
                length = sum((e.duration for e in m.voices.get(first, [])), start=Fraction(0)) or m.bar_length
                m.voices[v] = [Event(Fraction(0), length)]
            changed.append(v)
    return [v for v in VOICES if v in changed]


def _split_generated(answers: dict) -> tuple[dict, dict]:
    """correcciones.json without the rhythm/edits of the voices Coralis completed, and those apart."""
    from .model.fill_voices import ENSEMBLES

    fill = answers.get("fill") or {}
    # the new voices, and the parts a duet or trio leaves out (emptied); the tune moved to the top part stays
    slots = (ENSEMBLES.get(fill.get("group") or "") or {}).get("slots") or ()
    gen = set() if fill.get("pending") else (set(fill.get("voices") or [])
                                             | {v for v in fill.get("lowered") or [] if v not in slots})
    now, later = dict(answers), {"rhythm": {}, "edits": {}}
    for name in ("rhythm", "edits"):
        table = {}
        for idx, per in (answers.get(name) or {}).items():
            keep = {v: x for v, x in per.items() if v not in gen}
            late = {v: x for v, x in per.items() if v in gen}
            if keep:
                table[idx] = keep
            if late:
                later[name][idx] = late
        now[name] = table
    return now, later


def _fill_voices(voted, answers: dict, men: bool | None = None) -> bool:
    """The voices the user asked Coralis to add (correcciones.json → fill {voices, mode, pending}): made now,
    on the score with every correction, and saved as the editor saves a voice (rhythm), so that they are
    corrected in «Editar» like any note. What those voices had before is kept in fill.before (to take them
    away again). Returns whether the corrections changed."""
    from .model.fill_voices import complete, to_rows

    fill = answers.get("fill") or {}
    if not fill.get("pending") or not fill.get("voices"):
        return False
    voices = [v for v in fill["voices"] if v in ("soprano", "alto", "tenor", "bass")]
    # men's voices (the 8 under the clef): the new voices in men's ranges, whatever the tune's height
    from .model.fill_voices import ENSEMBLES

    group = fill.get("group", "auto")
    plan = ENSEMBLES.get(group)
    lowered = _arrange(voted, plan) if plan else []   # the tune moved / parts left out (name kept for old files)
    if plan:
        voices = [v for v in voices if v in plan["slots"]]
    info = complete(voted, voices, mode=fill.get("mode", "auto"), men=True if men else None, ensemble=group)
    rhythm = answers.setdefault("rhythm", {})
    edits = answers.setdefault("edits", {})
    before = {"rhythm": {}, "edits": {}}
    for idx, per in to_rows(voted, voices + lowered).items():
        for v, rows in per.items():
            old = (rhythm.get(idx) or {}).get(v)
            if old is not None:
                before["rhythm"].setdefault(idx, {})[v] = old
            rhythm.setdefault(idx, {})[v] = rows
            if v in (edits.get(idx) or {}):   # pitch fixes of the old notes: they go with them
                before["edits"].setdefault(idx, {})[v] = edits[idx].pop(v)
                if not edits[idx]:
                    edits.pop(idx)
    answers["fill"] = {"voices": voices, "mode": fill.get("mode", "auto"), "minor": info["minor"],
                       "group": group, "men": info["men"], "lowered": lowered, "before": before}
    return True


def _piano_hymn(cands) -> bool:
    """A hymn printed for the piano: the upper staff in close three-note chords (the right hand), the bass
    below (H. C. Benner's arrangements). Measured in Audiveris' readings (homr guesses chords less well):
    77-99 % of the upper staff's chords have three notes there, 0-6 % in a choir's hymn."""
    shares = sorted(c.score.three_on_top for c in cands if c.engine == "audiveris") or \
        sorted(c.score.three_on_top for c in cands)
    return bool(shares) and shares[len(shares) // 2] >= 0.5


def _piano_below(cands) -> bool:
    """The singers on the upper staff and a piano on the lower one («bass – chord», three or more notes at once:
    no choir's tenor and bass do that). Songbooks of the 40s-60s (Lillenas «Joyas favoritas»: «Adelante debemos ir»,
    «Conmigo estará», «Desde que Cristo me salvó»): 35-48 % of the lower staff's chords have three notes there,
    none of 100 hymns of the Adventist hymnal has 30 % (2026-12-15)."""
    shares = sorted(c.score.three_below for c in cands if c.engine == "audiveris") or \
        sorted(c.score.three_below for c in cands)
    return bool(shares) and shares[len(shares) // 2] >= 0.3


def validate_run(run_dir: Path, cfg: dict) -> dict:
    base_cfg = cfg
    cfg = cfg_for(run_dir, cfg)
    cands = load_candidates(run_dir, cfg)
    if not cands:
        raise FileNotFoundError(f"No hay lecturas en {run_dir / 'engines'}")

    voted, vote_issues, details = vote(cands, cfg)
    vote_issues += refine(voted, cfg)
    # for men's voices the parts are called Primer tenor, Segundo tenor… (the user asked, 2026-12-12)
    men = _men_for(_men_score(voted), corrections.load(run_dir).get("fill") or {})
    if _set_men(run_dir, men):
        cfg = cfg_for(run_dir, base_cfg)
    # the user's answers in the review (signs the engines missed): they win over the vote
    answers = corrections.load(run_dir)
    # measures added or removed by hand: everything else the user saved refers to the measures after that
    where = apply_structure(voted, answers)
    if len(where) != len(voted.measures) or any(o != n for o, n in where.items()):
        vote_issues = [i for i in vote_issues if i.measure is None or where.get(i.measure) is not None]
        for i in vote_issues:
            if i.measure is not None:
                i.measure = where[i.measure]
        by_new = {n: md for o, md in enumerate(details["measures"]) if (n := where.get(o)) is not None}
        details["measures"] = [by_new.get(k, {"index": k, "added_by_hand": True}) for k in range(len(voted.measures))]
    vote_issues += corrections.apply(voted, answers)
    fix_endings(voted)  # an ending marked "1.-6." by hand: the rest of it, and the next one is the 7th
    apply_signatures(voted, answers)  # time / key signatures given by hand (before the rhythm)
    # notes chosen by the user: no longer "readings disagree" / "does not match the image"
    decided = corrections.apply_voices(voted, answers)
    # the voices Coralis completed go in after the words are read (they would change how the lyrics are
    # placed: the 2nd rebuild after «Completar las voces» gave «Lluvias de gracia» other words)
    now, generated = _split_generated(answers)
    decided |= corrections.apply_rhythm(voted, now)  # notes moved by hand (rhythm), after the version chosen
    decided |= corrections.apply_edits(voted, now)  # pitches fixed by hand, after the version chosen
    vote_issues = [i for i in vote_issues if not (i.measure in decided and i.rule in ("votacion", "sintesis"))]
    if split_part_lines(voted):
        vote_issues.append(Issue("estructura", "info",
                                 "Las líneas de letra que empiezan a mitad de la pieza son de otras voces (los "
                                 "hombres responden con su propia letra), no estrofas: van en esas voces."))
    for n in drop_echo_lines(voted):
        vote_issues.append(Issue("estructura", "info",
                                 f"La línea de letra {n} repite la línea 1 (letra de otras voces en el coro): "
                                 "no se cuenta como estrofa."))
    lyrics_file = run_dir / LYRICS_FILE
    own = None
    if not lyrics_file.exists() and cfg.get("recognition", {}).get("own_lyrics_ocr", True):
        from .model.lyrics_text import verse_syllables
        from .ocr.lyrics_ocr import (audiveris_stanzas, complete, correct, coverage, drop_verses, lyric_slots,
                                      rows_for, skipped_words, stanzas)

        # Coralis' own reading of the lyrics lines, matched with the stanzas the vote found
        rows = rows_for(run_dir)
        theirs = audiveris_stanzas(voted)
        found = stanzas(rows, theirs) if rows else None
        slots = lyric_slots(voted)
        if found:
            noise = {n for n, t in enumerate(found, start=1) if t is None}
            if noise:   # a «stanza» that was only a speck read by Audiveris
                drop_verses(voted, noise)
                vote_issues.append(Issue("letra", "info", f"Se quitó {len(noise)} renglón(es) de letra que "
                                                          "Audiveris leyó de una mancha (casi sin texto)."))
                theirs = audiveris_stanzas(voted)
                found = [t for t in found if t is not None]
            own = [complete(verse_syllables(t), th) for t, th in zip(found, theirs)]
    if lyrics_file.exists():
        given = read_lyrics_file(lyrics_file)
        vote_issues += apply_lyrics_text(voted, given)
        # the user's text says how many stanzas there are: a further line the OCR read is not one (the
        # page footer «Arnhold (ITEM Funes); vocal la facilitada.» under «El Alfarero», read as stanza 2)
        extra = {n for m in voted.measures for evs in m.voices.values() for e in evs for n in e.lyrics
                 if n > len(given)} if given else set()
        if extra:   # (removed, not moved up as `drop_verses` does: they are not the user's words)
            for m in voted.measures:
                for evs in m.voices.values():
                    for e in evs:
                        for n in extra:
                            e.lyrics.pop(n, None)
            vote_issues.append(Issue("letra", "info", f"Se quitó {len(extra)} renglón(es) de letra leídos por el OCR "
                                                      f"que no están en el archivo de letra ({len(given)} estrofa(s))."))
    elif own and (len(own) >= 2 or min(coverage(o, th) for o, th in zip(own, theirs)) < 0.8):
        # stanzas stacked under the same notes (clean lines), or Audiveris lost much of the words:
        # Coralis' text is placed whole (as if the user gave a .txt). In a long through-composed
        # piece Audiveris read well, placing it all again only risks shifting it (see correct).
        # a stanza where Coralis read clearly fewer syllables than Audiveris skipped words («Sublime
        # gracia» lost «per-di-do fui, mi Dios me ha-lló»): it keeps Audiveris' words, mended
        short = skipped_words(own, theirs)
        kept = {v: [(t, syl, e) for t, syl, e in theirs[v - 1]] for v in short}
        placed = apply_lyrics_text(voted, own)
        for v in short:
            for m in voted.measures:
                for evs in m.voices.values():
                    for e in evs:
                        e.lyrics.pop(v, None)
            for t, syl, e in kept[v]:
                e.lyrics[v] = (t, syl)
        # a stanza that does not fit on the notes (other voices' words read on the same line…): its
        # Audiveris words stay, with the misread syllables mended
        failed = {int(m.group(1)) for i in placed if i.severity == "error"
                  for m in [re.match(r"La estrofa (\d+) del archivo", i.message)] if m} | short
        vote_issues += [i for i in placed if not (i.severity == "error" and i.message.startswith("La estrofa "))]
        mended = sum(correct(own[v - 1], theirs[v - 1], v, slots) for v in sorted(failed))
        vote_issues += merge_elisions(voted) if failed else []
        vote_issues.append(Issue("letra", "info", f"Letra leída por Coralis en la imagen ({len(own)} estrofa(s)), "
                                                  "colocada guiándose por lo que leyó Audiveris."
                                 + (f" La estrofa {', '.join(map(str, sorted(failed)))} no cabía en las notas: se dejó "
                                    f"la de Audiveris corrigiendo {mended} sílaba(s)." if failed else "")))
    elif own:
        # Audiveris read nearly everything: its words stay where they are, misread syllables are mended
        n = sum(correct(o, th, v, slots) for v, (o, th) in enumerate(zip(own, theirs), start=1))
        vote_issues += merge_elisions(voted)
        if n:
            vote_issues.append(Issue("letra", "info", f"Coralis volvió a leer la letra en la imagen y corrigió {n} sílaba(s) "
                                                      "que Audiveris había leído mal."))
    else:
        vote_issues += merge_elisions(voted)
    corrections.apply_lyrics(voted, answers)  # words typed note by note: they have the last word
    corrections.apply_voice_lyrics(voted, answers)  # a voice that sings other words, typed for it
    if generated["rhythm"] or generated["edits"]:
        decided |= corrections.apply_rhythm(voted, generated)
        decided |= corrections.apply_edits(voted, generated)
        corrections.apply_voice_lyrics(voted, answers)   # words typed in those voices
    piano = _piano_hymn(cands)
    below = not piano and _piano_below(cands)
    if (piano or below) and "fill" not in answers and not answers.get("piano_melody"):
        # printed for the piano: its chords are not the choir's parts. The tune (top note) is kept and
        # «Completar las voces» writes alto, tenor and bass (the user chose this, 2026-12-15); with the piano
        # only below, the soprano and alto printed above are kept and it writes tenor and bass. Once only:
        # if the user takes them away («Quitar»), they are not made again
        fill = ["alto", "tenor", "bass"] if piano else ["tenor", "bass"]
        answers["fill"] = {"voices": fill, "mode": "auto", "pending": True, "group": "auto"}
        answers["piano_melody"] = True
    if piano:
        vote_issues.append(Issue("estructura", "info",
                                 "Este himno está escrito para piano (acordes de tres notas en el pentagrama de "
                                 "arriba): se tomó la melodía y Coralis escribió contralto, tenor y bajo. Se "
                                 "pueden quitar o cambiar en «Editar → Completar las voces»."))
    elif below:
        vote_issues.append(Issue("estructura", "info",
                                 "El pentagrama de abajo es de piano (acordes de tres notas): se tomaron soprano y "
                                 "contralto del de arriba y Coralis escribió tenor y bajo. Se pueden quitar o cambiar "
                                 "en «Editar → Completar las voces»."))
    piano = piano or below
    if _fill_voices(voted, answers, men):   # «Completar las voces»: made once, then kept as notes written by hand
        corrections.save(run_dir, answers)
        # completed for men (chosen, or a low tune): the parts are named Primer tenor, Segundo tenor…
        if _set_men(run_dir, _men_for(men, answers["fill"])):
            cfg = cfg_for(run_dir, base_cfg)
    if piano:
        # what the readings said of the voices Coralis wrote, and the noteheads of the piano's chords (one
        # more than the choir's voices), no longer matter
        from .voting.vote import _VOICE_ES

        made = set((answers.get("fill") or {}).get("voices") or [])
        kept = []
        for i in vote_issues:
            if i.rule == "sintesis" or i.voice in made:
                continue
            if i.rule == "votacion" and i.voice is None and i.measure is not None:
                # «the readings disagree (soprano 3/10, contralto 3/10 …)»: only the tune's counts now
                parts = re.findall(r"([^(,]+?) (\d+(?:\.\d+)?/\d+(?:\.\d+)?)", i.message)
                left = [f"{name.strip()} {n}" for name, n in parts
                        if name.strip() not in {_VOICE_ES[v] for v in made}]
                if not left:
                    continue
                i.message = f"Las lecturas no se ponen de acuerdo ({', '.join(left)} votos para la versión elegida)."
            kept.append(i)
        vote_issues = kept
    # Readings disagreed, but the image confirms the chosen version: not doubtful anymore.
    confirmed = {m.index for m in voted.measures
                 if m.synth is not None and m.synth.similarity >= cfg.get("synthesis", {}).get("confirm", 0.95)}
    vote_issues = [i for i in vote_issues if not (i.rule == "votacion" and i.measure in confirmed)]
    for m, md in zip(voted.measures, details["measures"]):
        if m.synth is not None:
            md["image_similarity"] = round(m.synth.similarity, 3)
    issues = vote_issues + [i for i in run_rules(voted, cfg) if i.severity != "info"]
    # repeats and jumps: a D.S./D.C. whose target sign was not read cannot be written out
    issues += [Issue("repeticion", "aviso", msg, k) for k, msg in performance_order(voted)[1]]

    # the final file: the 4 voices, one verse after another (or stacked, if so configured)
    joined = merge_split_measures(voted)  # a measure cut by a system break is one measure
    final = expand_verses(joined) if cfg["output"].get("verses_separate", True) else joined
    title_file = run_dir / TITLE_FILE
    if title_file.exists() and title_file.read_text(encoding="utf-8").strip():
        voted.title = joined.title = final.title = title_file.read_text(encoding="utf-8").strip()
    voices_xml = run_dir / f"{_safe_name(voted.title or run_dir.name.rsplit('_', 2)[0])}.musicxml"
    _write_xml(to_music21(final, cfg), voices_xml)
    # the same music as printed: 2 staves, verses stacked, repeats and signs kept
    digital_xml = voices_xml.with_name(f"{voices_xml.stem} (copia digital).musicxml")
    _write_xml(to_two_staves(joined, cfg), digital_xml)
    (run_dir / "votacion.json").write_text(json.dumps(details, indent=2, ensure_ascii=False), encoding="utf-8")

    # The notehead check alone seldom tells a right measure from a wrong one: in the 9 hand-made
    # hymns, 91 % of the measures it alone flagged had every note right — as many as the measures
    # with no warning at all (90 %) (2026-11-21). Its telling sign is a note in the wrong place: an
    # expected head missing AND a printed head unexplained, with low similarity (a tenor an octave
    # high, «Mi Dios majestuoso» c.17-18: 2 of 6 such measures were wrong, 1 of 10 otherwise).
    # Otherwise it stays in the report, and the measure is doubtful only if something else is.
    if cfg.get("synthesis", {}).get("alone_is_doubtful", False) is False:
        by_index = {m.index: m for m in voted.measures}
        other = {i.measure for i in issues
                 if i.severity != "info" and i.rule not in ("sintesis", "letra") and i.measure is not None}
        for i in issues:
            if i.rule != "sintesis" or i.severity == "info" or i.measure in other:
                continue
            r = getattr(by_index.get(i.measure), "synth", None)
            if not (r and r.missing and r.extra and r.similarity < 0.75):
                i.severity = "info"
    doubtful = sorted({i.measure for i in issues if i.severity != "info" and i.measure is not None})
    _write_versions(run_dir, voted, sorted(set(doubtful) | decided), cfg,  # decided: can be changed again
                    answers.get("edits"))
    _write_notes(run_dir, voted)
    result = {
        "readings": [c.label for c in cands],
        "measures": len(voted.measures),
        "verses": voted.verses,
        "doubtful_measures": [voted.measures[i].label for i in doubtful],
        "issues": [{**i.to_dict(),
                    "measure_label": voted.measures[i.measure].label if i.measure is not None else None}
                   for i in issues],
    }
    (run_dir / "validation.json").write_text(json.dumps(result, indent=2, ensure_ascii=False), encoding="utf-8")

    by_engine: dict[str, int] = {}
    for c in cands:
        by_engine[c.engine] = by_engine.get(c.engine, 0) + 1
    source = ", ".join(f"{e} ×{n}" for e, n in by_engine.items())
    report = write_report(
        voted, issues, cfg, run_dir, f"votación entre {len(cands)} lecturas ({source})",
        files={"Partitura final en 4 voces (MusicXML)": f"../{voices_xml.name}",
               "Copia digital en 2 pentagramas (MusicXML)": f"../{digital_xml.name}",
               "Detalle de la votación (JSON)": "../votacion.json"},
    )
    result["report"] = str(report)
    result["voices_xml"] = str(voices_xml)
    # what the review window shows: every measure with its signs and its crop of the image
    (run_dir / "compases.json").write_text(json.dumps([
        {"index": m.index, "label": m.label, "system": m.system,
         "crop": f"report/img/m{m.index:03d}.png", "marks": corrections.marks_json(m.marks),
         # where the measure is in the image (for tools that read what is printed over it, e.g. chord names)
         "geometry": m.geometry, "geometry_dir": str(m.geometry_dir) if m.geometry_dir else None}
        for m in voted.measures], ensure_ascii=False, default=list), encoding="utf-8")
    result["digital_xml"] = str(digital_xml)
    (run_dir / "final.txt").write_text(voices_xml.name, encoding="utf-8")
    return result

