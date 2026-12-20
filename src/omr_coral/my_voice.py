"""«Para mi voz»: what one singer can sing of a hymn already in Coralis, and the words with the chords.

Everything works on the data of `Api.playback_data` (the file for practice): per voice its notes
{start, dur, midi} in quarter notes and its words {start, text, syl}, and every measure {start, length,
time, key, silent}. Nothing here reads images or audio.

- `RANGES`: a comfortable range for each kind of voice (midi, lowest and highest).
- `options(data, low, high)`: the parts this singer could sing, each with how much of it falls inside
  the range: the tune, the tune an octave lower, the tune in another key, a second voice under the tune
  (thirds or sixths, on the notes of the chord), that second voice an octave lower (a tenth under the
  tune: for a bass), and the voices that are written (alto, tenor, bass). The best ones are marked.
- `chord_sheet(data, …)`: the words with the chord names over the syllable where each chord starts,
  stanza by stanza, as people play by ear; Spanish (Do, Rem) or English (C, Dm), simple (no sevenths, no
  other bass) or complete, in any key, with the capo that gives easy guitar shapes.
"""
from __future__ import annotations

import re
import statistics

from .accompaniment import _MAJOR, VOICES, harmony, minor_key, tonic_pc

# comfortable ranges (midi, lowest and highest) of each kind of voice
RANGES = {
    "soprano": ("Soprano", 60, 79),    # do4 – sol5
    "alto": ("Contralto", 55, 74),     # sol3 – re5
    "tenor": ("Tenor", 48, 67),        # do3 – sol4
    "baritone": ("Barítono", 45, 64),  # la2 – mi4
    "bass": ("Bajo", 41, 60),          # fa2 – do4
}


def range_of(voice: str) -> tuple[int, int]:
    """(lowest, highest) midi of a kind of voice («bass») or of a range given by the singer («41-60»)."""
    m = re.fullmatch(r"(\d+)-(\d+)", str(voice or ""))
    if m:
        a, b = sorted((int(m.group(1)), int(m.group(2))))
        if 24 <= a and b <= 96 and b - a >= 5:
            return a, b
    return RANGES.get(voice, RANGES["bass"])[1:]


VOICE_NAMES = {"soprano": "soprano", "alto": "contralto", "tenor": "tenor", "bass": "bajo"}
_EPS = 1e-6


# ------------------------------------------------------------------ what one singer can sing
def melody_voice(data: dict) -> dict | None:
    """The voice that carries the tune: the soprano, or the voice with the most notes if it is empty."""
    voices = [v for v in data["voices"] if v["notes"]]
    if not voices:
        return None
    sop = next((v for v in voices if v["id"] == "soprano"), None)
    return sop or max(voices, key=lambda v: len(v["notes"]))


def _key_at(data: dict, t: float) -> int:
    fifths = data.get("key", 0)
    for m in data["measures"]:
        if m["start"] <= t + _EPS:
            fifths = m.get("key", fifths)
        else:
            break
    return fifths


def _seg_at(segs: list[dict], t: float) -> dict | None:
    for s in segs:
        if s["start"] - _EPS <= t < s["end"] - _EPS:
            return s
    return None


def _in_scale(midi: int, fifths: int) -> bool:
    return (midi - tonic_pc(fifths)) % 12 in _MAJOR


def second_under(data: dict, melody: list[dict], segs: list[dict] | None = None) -> list[dict]:
    """A second voice under the tune, note by note: a note of the chord sounding then, a third under the
    tune when it can be (3-4 semitones), else a sixth (8-9), else a fourth, moving as little as it can from
    its previous note (a third then a sixth then a third again would jump about); with no chord, the third
    of the scale under it. Same rhythm as the tune (the words go with it)."""
    segs = harmony(data) if segs is None else segs
    cost_of_gap = {3: 0.0, 4: 0.0, 8: 1.5, 9: 1.5, 5: 2.5}
    out, prev, prev_end = [], None, None
    for n in sorted(melody, key=lambda x: x["start"]):
        top, fifths = n["midi"], _key_at(data, n["start"])
        seg = _seg_at(segs, n["start"])
        tones = {(seg["root"] + i) % 12 for i in seg["shape"]} if seg else set()
        joined = prev is not None and n["start"] - prev_end < 2   # (after a long rest it starts afresh)
        cands = [(cost + (0.35 * abs(top - g - prev) if joined else 0), top - g)
                 for g, cost in cost_of_gap.items() if (top - g) % 12 in tones]
        if cands:
            pick = min(cands)[1]
        else:   # no chord here (or the tune is off it): the third of the scale under it
            pick = next((top - g for g in (3, 4) if _in_scale(top - g, fifths)), top - 3)
        out.append(dict(n, midi=pick))
        prev, prev_end = pick, n["start"] + n["dur"]
    return out


def _fit(notes: list[dict], low: int, high: int) -> float:
    """The share of the singing time (by duration) inside the range."""
    total = sum(n["dur"] for n in notes)
    if not total:
        return 0.0
    return sum(n["dur"] for n in notes if low <= n["midi"] <= high) / total


def _median(notes: list[dict]) -> float:
    return statistics.median(n["midi"] for n in notes) if notes else 0.0


def _shift(notes: list[dict], k: int) -> list[dict]:
    return [dict(n, midi=n["midi"] + k) for n in notes]


def options(data: dict, low: int, high: int) -> list[dict]:
    """What this singer (range low–high, midi) can sing: [{id, label, notes, words, shift, fit, low, high,
    best}], the best ones first. `fit` = share of the singing time inside the range; `best` marks the ones
    that fit (≥95 %, or the closest if none does). `shift` is the key change in semitones (0 = as written):
    the other options are in the hymn's key."""
    mel = melody_voice(data)
    if mel is None:
        return []
    segs = harmony(data)
    words = mel.get("words", [])
    second = second_under(data, mel["notes"], segs)
    cands = [
        ("melodia", "La melodía", mel["notes"], words, 0),
        ("octava", "La melodía una octava abajo", _shift(mel["notes"], -12), words, 0),
        ("segunda", "Segunda voz (terceras y sextas abajo)", second, words, 0),
        ("decima", "Segunda voz una octava abajo (décimas, para voz grave)", _shift(second, -12), words, 0),
    ]
    if _median(mel["notes"]) < 64:   # a tune sung by men (a quartet): women sing it an octave up
        cands.insert(1, ("octava_arriba", "La melodía una octava arriba", _shift(mel["notes"], 12), words, 0))
    for v in data["voices"]:   # the voices written in the hymn (other than the tune)
        if v is not mel and v["notes"] and v["id"] in VOICES:
            cands.append((f"voz:{v['id']}", f"La voz de {v.get('name') or VOICE_NAMES[v['id']]} (escrita)",
                          v["notes"], v.get("words") or words, 0))
    out = []
    for oid, label, notes, ws, k in cands:
        out.append({"id": oid, "label": label, "notes": notes, "words": ws, "shift": k,
                    "fit": round(_fit(notes, low, high), 3),
                    "low": min(n["midi"] for n in notes), "high": max(n["midi"] for n in notes)})
    # the tune in the key that fits this singer best (if neither it nor its octave fits as written)
    if max(o["fit"] for o in out if o["id"].startswith(("melodia", "octava"))) < 0.95:
        center = (low + high) / 2
        best = max((k for k in range(-24, 13) if k not in (0, -12, 12, -24)),
                   key=lambda k: (round(_fit(_shift(mel["notes"], k), low, high), 2),
                                  -abs(_median(mel["notes"]) + k - center), -abs(k)))
        key = best + 12 if best < -12 else best   # the key change; below that, sung an octave down
        notes = _shift(mel["notes"], best)
        label = f"La melodía en {_key_label(data, best)}, {_move_text(best)}"
        out.append({"id": "tono", "label": label, "notes": notes, "words": words, "shift": key,
                    "fit": round(_fit(notes, low, high), 3),
                    "low": min(n["midi"] for n in notes), "high": max(n["midi"] for n in notes)})
    center = (low + high) / 2
    out.sort(key=lambda o: (-round(o["fit"], 2), abs(_median(o["notes"]) - center)))
    top = out[0]["fit"]
    for o in out:
        o["best"] = o["fit"] >= 0.95 or o["fit"] >= top - 1e-9
    return out


_STEPS = {1: "medio tono", 2: "un tono", 3: "un tono y medio", 4: "dos tonos", 5: "dos tonos y medio", 6: "tres tonos",
          7: "tres tonos y medio", 8: "cuatro tonos", 9: "cuatro tonos y medio", 10: "cinco tonos", 11: "cinco tonos y medio"}


def _move_text(k: int) -> str:
    """How far a part moves, said plainly: «casi 2 octavas más grave», «un tono más alta»."""
    n, down = abs(k), k < 0
    way = "más grave" if down else "más aguda"
    octs = round(n / 12)
    diff = n - 12 * octs
    if octs and abs(diff) <= 2:
        o = f"{octs} octava{'s' if octs > 1 else ''}"
        return f"{o} {way}" if not diff else f"{'casi' if diff < 0 else 'poco más de'} {o} {way}"
    octs, rest = divmod(n, 12)
    if not octs:
        return f"{_STEPS[rest]} {'más grave' if down else 'más alta'}"
    return f"{octs} octava{'s' if octs > 1 else ''} y {_STEPS[rest]} {way}"


def _key_label(data: dict, shift: int) -> str:
    """The key the hymn sounds in when moved `shift` semitones («Si», «Rem»), as the chord sheet names it."""
    minor, _ = minor_key(data)
    fifths = data.get("key", 0)
    tonic = (tonic_pc(fifths) + (9 if minor else 0) + shift) % 12
    flats = fifths < 0 if not shift % 12 else tonic in (5, 10, 3, 8, 1)
    return note_name(tonic, flats, "es") + ("m" if minor else "")


def _shift_label(k: int) -> str:
    n = abs(k)
    word = "semitono" if n == 1 else "semitonos"
    return f"{n} {word} más {'alto' if k > 0 else 'grave'}"


# ------------------------------------------------------------------ the words with the chords
_EN = {0: "C", 1: "C#", 2: "D", 3: "D#", 4: "E", 5: "F", 6: "F#", 7: "G", 8: "G#", 9: "A", 10: "A#", 11: "B"}
_EN_FLAT = {1: "Db", 3: "Eb", 6: "Gb", 8: "Ab", 10: "Bb"}
_ES = {"C": "Do", "D": "Re", "E": "Mi", "F": "Fa", "G": "Sol", "A": "La", "B": "Si"}
_QUALITY = {"M": "", "m": "m", "7": "7", "m7": "m7", "maj7": "maj7", "dim": "°", "m7b5": "m7(b5)",
            "dim7": "°7", "sus4": "sus4", "aug": "+", "7sus4": "7sus4", "sus2": "sus2"}
_SIMPLE = {"7": "M", "maj7": "M", "m7": "m", "sus4": "M", "7sus4": "M", "sus2": "M", "aug": "M",
           "m7b5": "dim", "dim7": "dim"}
# easy guitar keys (open shapes): major and minor
_OPEN_MAJOR = {0: "C", 7: "G", 2: "D", 9: "A", 4: "E"}
_OPEN_MINOR = {9: "A", 4: "E", 2: "D"}


def note_name(pc: int, flats: bool, lang: str = "es") -> str:
    pc %= 12
    en = _EN_FLAT[pc] if flats and pc in _EN_FLAT else _EN[pc]
    if lang == "en":
        return en.replace("b", "♭") if len(en) > 1 and en[1] == "b" else en.replace("#", "♯")
    return _ES[en[0]] + en[1:].replace("b", "♭").replace("#", "♯")


def chord_name(root: int, quality: str, bass: int | None, flats: bool, lang: str = "es",
               simple: bool = False) -> str:
    if simple and quality in ("dim", "dim7", "m7b5"):
        root, quality = root - 4, "M"   # a diminished chord stands for the dominant a third under it (A♯° → F♯)
    elif simple:
        quality = _SIMPLE.get(quality, quality)
    name = note_name(root, flats, lang) + _QUALITY.get(quality, "")
    if not simple and bass is not None and bass % 12 != root % 12:
        name += "/" + note_name(bass, flats, lang)
    return name


def capo_for(tonic: int, minor: bool) -> tuple[int, int | None]:
    """(fret, tonic of the shapes): the lowest capo fret (0-7) that turns the key into one with easy open
    shapes (C, G, D, A, E; Am, Em, Dm); (0, None) if none does."""
    table = _OPEN_MINOR if minor else _OPEN_MAJOR
    for fret in range(0, 8):
        if (tonic - fret) % 12 in table:
            return fret, (tonic - fret) % 12
    return 0, None


def _flats(fifths: int) -> bool:
    return fifths < 0


def _reduce(segs: list[dict], measures: list[dict], simple: bool) -> list[dict]:
    """Fewer chords, as a guitarist plays them, in each half of a long measure (the whole measure when it is
    short or in 3): simple = the chord that sounds longest; complete = also any other chord that lasts two
    beats (a shorter one, passing between the voices, is left out)."""
    from .accompaniment import beat_q

    out: list[dict] = []
    for m in measures:
        if m.get("silent"):
            continue
        a, b = m["start"], m["start"] + m["length"]
        beat = beat_q(m["time"])
        parts = [(a, b)]
        if m["length"] >= 4 - _EPS and m["time"][0] % 3:
            parts = [(a, a + m["length"] / 2), (a + m["length"] / 2, b)]
        for x, y in parts:
            here = [(min(s["end"], y) - max(s["start"], x), s) for s in segs if s["start"] < y - _EPS and s["end"] > x + _EPS]
            if not here:
                continue
            if simple:
                keep = [max(here, key=lambda d: d[0])[1]]
            else:
                top = max(here, key=lambda d: d[0])[1]
                keep = [s for d, s in here if s is top or d >= min(2 * beat, y - x) - _EPS]
            for s in keep:
                out.append(dict(s, start=max(s["start"], x)))
    return out


def _lines(words: list[dict], measures: list[dict]) -> list:
    """The tune's syllables in lines: a new line after ; : . ! ? (or a comma once the line is long, or a long
    note when the line is long), and at every silent measure (between stanzas: the list then holds a None)."""
    silent = [m["start"] for m in measures if m.get("silent")]
    ws = sorted(words, key=lambda w: w["start"])
    lines: list = [[]]
    for k, w in enumerate(ws):
        if lines[-1] and any(lines[-1][-1]["start"] < a < w["start"] for a in silent):
            lines += [None, []]
        lines[-1].append(w)
        text = w["text"].rstrip()
        length = sum(len(x["text"]) for x in lines[-1])
        gap = ws[k + 1]["start"] - w["start"] if k + 1 < len(ws) else 0
        if (re.search(r"[;:.!?]$", text) or (text.endswith(",") and length > 22)
                or (gap >= 2 and length > 16 and w.get("syl") in (None, "single", "end"))
                or (length > 34 and w.get("syl") in (None, "single", "end"))):
            lines.append([])
    return [ln for ln in lines if ln is None or ln]


def chord_sheet(data: dict, lang: str = "es", simple: bool = False, shift: int = 0,
                capo: bool = True) -> dict:
    """The words of the tune with the chords over them: {text, key, capo}. `shift` moves it to another key
    (semitones); with `capo`, the chords are written as the shapes to play with the capo on the fret that
    gives easy ones (the real key is said at the top)."""
    mel = melody_voice(data)
    if mel is None:
        return {"text": "", "key": "", "capo": 0}
    words = mel.get("words") or next((v["words"] for v in data["voices"] if v.get("words")), [])
    segs = _reduce(harmony(data), data["measures"], simple)
    minor, _ = minor_key(data)
    fifths = data.get("key", 0)
    tonic = (tonic_pc(fifths) + (9 if minor else 0) + shift) % 12
    flats = fifths < 0 if not shift else tonic in (5, 10, 3, 8, 1)
    fret, shapes = capo_for(tonic, minor) if capo else (0, None)
    key_name = note_name(tonic, flats, lang) + ("m" if minor else "")

    def name(seg: dict) -> str:
        return chord_name(seg["root"] + shift - fret, seg["quality"],
                          None if seg.get("bass") is None else seg["bass"] + shift - fret,
                          flats and not fret, lang, simple)

    rows = [f"Tono: {key_name}" + (f"  ·  Cejilla en el traste {fret} (posiciones de "
                                   f"{note_name(shapes, False, lang)}{'m' if minor else ''})" if fret else "")]
    lines = _lines(words, data["measures"])
    flat_ws = [w for ln in lines if ln for w in ln]
    nexts = {id(w): (flat_ws[k + 1]["start"] if k + 1 < len(flat_ws) else 1e9) for k, w in enumerate(flat_ws)}
    stanza, last, first = 1, None, True
    rows += ["", f"Estrofa {stanza}"]
    for line in lines:
        if line is None:
            stanza += 1
            rows += ["", f"Estrofa {stanza}"]
            last = None
            continue
        lyr, chords = "", ""
        for w in line:
            lo = -1e9 if first else w["start"] - _EPS
            first = False
            here = [s for s in segs if lo <= s["start"] < nexts[id(w)] - _EPS]
            for s in here:
                nm = name(s)
                if nm == last:
                    continue
                chords += " " * max(len(lyr) - len(chords), 1 if chords else 0) + nm
                last = nm
            piece = w["text"].replace("‿", " ").strip()
            lyr += piece + ("" if w.get("syl") in ("begin", "middle") else " ")
            if len(chords) >= len(lyr):   # leave room for the next chord name
                lyr += " " * (len(chords) - len(lyr) + 1)
        rows += [chords.rstrip(), re.sub(r" {2,}", " ", lyr).rstrip() if not chords else lyr.rstrip()]
    return {"text": "\n".join(rows).strip() + "\n", "key": key_name, "capo": fret}


# ------------------------------------------------------------------ the singer's part as a score
_KINDS = {"M": "major", "m": "minor", "7": "dominant-seventh", "m7": "minor-seventh", "maj7": "major-seventh",
          "dim": "diminished", "m7b5": "half-diminished", "dim7": "diminished-seventh", "sus4": "suspended-fourth",
          "7sus4": "suspended-fourth", "aug": "augmented", "sus2": "suspended-second"}


def _staff(data: dict, notes: list[dict], words: list[dict], key_shift: int, pid: str, name: str):
    """One staff: `notes` (in the written key) moved `key_shift`, with the words, in the clef its notes need."""
    from music21 import clef, stream

    from .accompaniment import _layers, _write_staff

    part = stream.Part(id=pid)
    part.partName = name
    mids = sorted(n["midi"] + key_shift for n in notes)
    mid = mids[len(mids) // 2] if mids else 60
    first = clef.TrebleClef() if mid >= 60 else clef.Treble8vbClef() if mid >= 53 else clef.BassClef()
    _write_staff(part, _layers(notes), data, key_shift, first, words or [])
    return part


CHORD_MODES = ("text", "symbol", "none")


def _add_chords(part, data: dict, key_shift: int, simple: bool, mode: str = "symbol") -> None:
    """The chord names above a staff (as on the sheet: simple or complete), spelled in the key it sounds in.
    `mode`: «symbol» = chord symbols (MuseScore transposes them, and PLAYS them unless told not to),
    «text» = the same names as plain text above the staff (they never sound), «none» = no chords."""
    from music21 import expressions, harmony, stream

    if mode == "none":
        return

    from .accompaniment import _spelled
    from .model.transpose import key_after

    segs = _reduce(harmony_of(data), data["measures"], simple)
    meas = list(part.getElementsByClass(stream.Measure))
    last = None
    for seg in segs:
        k = next((i for i, m in enumerate(data["measures"])
                  if m["start"] - _EPS <= seg["start"] < m["start"] + m["length"] - _EPS), None)
        if k is None or k >= len(meas):
            continue
        m = data["measures"][k]
        base = m.get("key", data.get("key", 0))
        fifths = key_after(base, key_shift) if key_shift else base
        quality = seg["quality"]
        root, bass = seg["root"], seg.get("bass")
        if simple and quality in ("dim", "dim7", "m7b5"):
            root, quality, bass = root - 4, "M", None
        elif simple:
            quality, bass = _SIMPLE.get(quality, quality), None
        name = (root, quality, bass)
        if name == last:
            continue
        last = name
        r = _spelled(60 + (root + key_shift) % 12, fifths).name
        kw = {"root": r, "kind": _KINDS.get(quality, "major")}
        if bass is not None and bass % 12 != root % 12:
            kw["bass"] = _spelled(48 + (bass + key_shift) % 12, fifths).name
        cs = harmony.ChordSymbol(**kw)
        cs.writeAsChord = False
        if mode == "text":
            figure = re.sub(r"(?<=[A-G])-", "♭", cs.figure).replace("#", "♯")
            te = expressions.TextExpression(figure)
            te.placement = "above"
            meas[k].insert(float(seg["start"] - m["start"]), te)
        else:
            meas[k].insert(float(seg["start"] - m["start"]), cs)


def part_score(data: dict, option: dict, semitones: int = 0, simple: bool = False, chords: str = "symbol"):
    """The singer's part (an option of `options`) as a score of one staff, with the words and the chord
    names above it, in the option's key moved `semitones` more (the player's tone)."""
    from music21 import metadata, stream

    key_shift = option["shift"] + semitones
    notes = [dict(n, midi=n["midi"] - option["shift"]) for n in option["notes"]]   # back to the written key
    score = stream.Score()
    score.metadata = metadata.Metadata(title=data.get("title") or "")
    score.metadata.composer = f"Mi voz: {option['label'].lower()} (Coralis)"
    part = _staff(data, notes, option.get("words") or [], key_shift, "mine", "Mi voz")
    _add_chords(part, data, key_shift, simple, chords)
    score.insert(0, part)
    return score


def group_score(data: dict, plan: dict, names: list[str], semitones: int = 0, simple: bool = False,
                chords: str = "symbol"):
    """A sharing of `group_plans` as a score: a staff per singer (their name, their part, the words), the
    highest part on top, the chord names above it; in the sharing's key moved `semitones` more."""
    from music21 import metadata, stream

    key_shift = plan["shift"] + semitones
    score = stream.Score()
    score.metadata = metadata.Metadata(title=data.get("title") or "")
    score.metadata.composer = "Reparto: " + ", ".join(f"{names[x['singer']]}: {x['label']}" for x in plan["parts"])
    parts = sorted(plan["parts"], key=lambda x: -_median(x["notes"]))
    for k, x in enumerate(parts):
        notes = [dict(n, midi=n["midi"] - plan["shift"]) for n in x["notes"]]   # back to the written key
        part = _staff(data, notes, x.get("words") or [], key_shift, f"p{k}", names[x["singer"]])
        if k == 0:
            _add_chords(part, data, key_shift, simple, chords)
        score.insert(0, part)
    return score


def harmony_of(data: dict) -> list[dict]:
    return harmony(data)


def guitar_part(data: dict, simple: bool = True) -> list[dict]:
    """A guitar playing the chords of the sheet (`_reduce`, simple or complete): the bass on the chord's first
    beat (in 4/4 the fifth on the third), the chord strummed down on the other beats (in 6/8 the bass on each
    beat and the chord on the other eighths); a strum = the chord's notes one after the other, a little apart."""
    from .accompaniment import _COLOR_SHAPES, _SHAPES, beat_q

    shapes = dict(_SHAPES)
    shapes.update(_COLOR_SHAPES)
    segs = _reduce(harmony_of(data), data["measures"], simple)
    notes: list[dict] = []

    def strum(t: float, until: float, tones: list[int], vel: float) -> None:
        for k, midi in enumerate(tones):
            at = t + 0.025 * k
            notes.append({"start": at, "dur": max(0.1, until - at), "midi": midi, "vel": round(vel - 0.02 * k, 3)})

    for i, s in enumerate(segs):
        m = next((m for m in data["measures"]
                  if m["start"] - _EPS <= s["start"] < m["start"] + m["length"] - _EPS), None)
        if m is None:
            continue
        end = m["start"] + m["length"]
        if i + 1 < len(segs):
            end = min(end, segs[i + 1]["start"])
        if end - s["start"] < 0.25 - _EPS:
            continue
        root, quality, bass = s["root"] % 12, s["quality"], s.get("bass")
        if simple and quality in ("dim", "dim7", "m7b5"):
            root, quality, bass = (root - 4) % 12, "M", None
        elif simple:
            quality, bass = _SIMPLE.get(quality, quality), None
        low = (bass if bass is not None else root) % 12
        bass_m = 40 + (low - 40) % 12                       # mi2 … re♯3: the guitar's low strings
        fifth = bass_m + 7 if bass_m + 7 < 52 else bass_m - 5
        tones = sorted({52 + (root + x - 52) % 12 for x in shapes.get(quality, (0, 4, 7))})   # mi3 … re♯4
        if len(tones) < 4:
            tones.append(tones[0] + 12)
        beat = beat_q(m["time"])
        step = 0.5 if beat == 1.5 else beat
        hits = []
        t = s["start"]
        while t < end - _EPS:
            hits.append(t)
            t += step
        for j, t in enumerate(hits):
            nxt = min(t + step, end)
            on_beat = beat != 1.5 or abs((t - m["start"]) % 1.5) < _EPS
            if j == 0:
                notes.append({"start": t, "dur": end - t, "midi": bass_m, "vel": 0.62})
                if len(hits) == 1:
                    strum(t + 0.02, end, tones, 0.48)
            elif beat == 1.5 and on_beat:
                notes.append({"start": t, "dur": nxt - t, "midi": bass_m, "vel": 0.55})
            elif beat != 1.5 and j == 2 and len(hits) >= 4:
                notes.append({"start": t, "dur": nxt - t, "midi": fifth, "vel": 0.55})
            else:
                strum(t, nxt, tones, 0.46 if on_beat else 0.4)
    return notes


_OCTAVE_TEXT = {-24: " dos octavas abajo", -12: " una octava abajo", 0: "", 12: " una octava arriba"}


def group_lines(data: dict) -> list[tuple[str, str, list[dict], list[dict]]]:
    """The lines a group can share out: the tune, the second voice and the voices written in the hymn
    [(role, label, notes, words)], in the hymn's key."""
    mel = melody_voice(data)
    if mel is None:
        return []
    words = mel.get("words", [])
    lines = [("melodia", "la melodía", mel["notes"], words),
             ("segunda", "la segunda voz (terceras y sextas abajo)", second_under(data, mel["notes"], harmony(data)), words)]
    for v in data["voices"]:
        if v is not mel and v["notes"] and v["id"] in VOICES:
            lines.append((f"voz:{v['id']}", f"la voz de {v.get('name') or VOICE_NAMES[v['id']]} (escrita)",
                          v["notes"], v.get("words") or words))
    return lines


def group_plans(data: dict, ranges: list[tuple[int, int]], top: int = 3) -> list[dict]:
    """Several people singing together (`ranges`, one per singer): one key for all, and which line each one
    sings, in the octave that fits them. Someone always sings the tune and no two sing the same line. Best
    first: all of them fit (≥95 %), then what sounds as written (`_sound`); if not, the one that fits best.
    [{shift, fit, parts: [{singer, role, label, notes, words, fit, low, high}]}]."""
    from itertools import permutations

    lines = group_lines(data)
    ranges = list(ranges)[:4]
    if not lines or not ranges or len(ranges) > len(lines):
        return []
    plans = []
    for t in range(-7, 8):
        # for each singer and line: the octave that fits best (then the one nearest the middle of the voice)
        cell = {(i, j): cell_fit(line[2], rng, t) for i, rng in enumerate(ranges) for j, line in enumerate(lines)}
        for pick in permutations(range(len(lines)), len(ranges)):
            if 0 not in pick:   # someone sings the tune
                continue
            fits = [cell[i, j][0] for i, j in enumerate(pick)]
            plans.append((min(fits), sum(fits) / len(fits), _sound(pick, cell, lines, ranges, t), abs(t), t, pick))
    # all fit (≥95 %): what sounds best (`_sound`: also a smaller key change); if not, what fits more
    plans.sort(key=lambda p: (p[0] < 0.95, 0 if p[0] >= 0.95 else -round(p[0], 2), p[2], -p[1]))
    out, seen = [], set()
    for fmin, favg, _, _, t, pick in plans:
        same = tuple(sorted((tuple(ranges[i]), j) for i, j in enumerate(pick)))   # two singers of one voice swapped
        if pick in seen or same in seen:   # (or the same sharing in another key: only the best key)
            continue
        seen.update((pick, same))
        parts = []
        for i, j in enumerate(pick):
            role, label, notes, words = lines[j]
            f, o = cell_fit(lines[j][2], ranges[i], t)
            moved = _shift(notes, t + o)
            parts.append({"singer": i, "role": role, "label": label + _OCTAVE_TEXT[o], "notes": moved,
                          "words": words, "fit": f, "low": min(n["midi"] for n in moved),
                          "high": max(n["midi"] for n in moved)})
        out.append({"shift": t, "fit": round(fmin, 3), "average": round(favg, 3), "parts": parts})
        if len(out) >= top:
            break
    return out


def _sound(pick: tuple, cell: dict, lines: list, ranges: list, t: int) -> float:
    """How far a sharing is from sounding as written (lower is better): a line moved an octave, two singers
    crossing (the higher voice singing the lower line), a made-up second voice where a written one exists."""
    cost = 0.0
    heard = []
    for i, j in enumerate(pick):
        o = cell[i, j][1]
        cost += abs(o) / 12 * 0.04
        cost += 0.0 if lines[j][0].startswith("voz:") or j == 0 else 0.015
        heard.append((sum(ranges[i]) / 2, _median(lines[j][2]) + t + o))
        cost += abs(heard[-1][1] - heard[-1][0]) * 0.002   # each line near the middle of its singer's voice
    for a in range(len(heard)):
        for b in range(a + 1, len(heard)):
            (ra, pa), (rb, pb) = heard[a], heard[b]
            if ra != rb and (ra - rb) * (pa - pb) < 0:
                cost += 0.05
    return round(cost + abs(t) * 0.006, 4)   # (an octave move weighs as much as ~7 semitones of key change)


def cell_fit(notes: list[dict], rng: tuple[int, int], t: int) -> tuple[float, int]:
    """(fit, octave) of a line for a singer in the key `t`: the octave that fits best (the middle of the voice
    on a tie), as `group_plans` chooses it."""
    low, high = rng
    center = (low + high) / 2
    o = max(_OCTAVE_TEXT, key=lambda o: (round(_fit(notes, low - t - o, high - t - o), 2),
                                         -abs(_median(notes) + t + o - center)))
    return round(_fit(notes, low - t - o, high - t - o), 3), o
