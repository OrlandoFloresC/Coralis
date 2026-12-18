"""An accompaniment track («pista») made from the hymn itself.

A hymn printed in four voices already says which chord sounds on every beat, so the accompaniment
does not invent the harmony: it reads it from the voices and plays it the way a church pianist
would. Three styles, all sober (sacred music: no drums, no pop rhythms):

- «himno»:     the four voices as written, the bass doubled an octave below (as in the service);
- «arpegio»:   melody and alto in the right hand, the chord broken in eighths in the left;
- «sostenido»: long chords under the melody, the bass in octaves (calm, organ-like).

Plus an introduction (the last phrase of the first stanza), a short interlude on the silent measure
between stanzas (the last chord, then the dominant leading in), and a held final chord.

Input and output have the shape of `Api.playback_data` (measures with their start and length in
quarter notes, voices with notes {start, dur, midi}); the accompaniment is one more voice, «piano»,
whose notes carry a velocity (0-1).
"""

from __future__ import annotations

import contextvars
import copy
import re

VOICES = ("soprano", "alto", "tenor", "bass")
STYLES = {"arpegio": "Arpegiado suave", "sostenido": "Acordes largos", "alternando": "Alternando (bajo y acorde por turnos)",
          "marcado": "Bajo marcado (bajo grave y corcheas que suben)",
          "pianista": "Como un pianista (bajo tranquilo, acordes que no doblan la melodía)",
          "moderno": "Alabanza moderna (más movido: acordes con ritmo, bajo en octavas)",
          "himno": "Las 4 voces (para ensayar)"}
SHORT = {"himno": "4 voces", "arpegio": "arpegiada", "sostenido": "acordes largos", "alternando": "alternando", "marcado": "bajo marcado",
         "pianista": "pianista", "moderno": "alabanza moderna"}   # for file names

# chord shapes, as intervals from the root, best first when two fit equally
_SHAPES = [
    ("M", (0, 4, 7)), ("m", (0, 3, 7)), ("7", (0, 4, 7, 10)), ("m7", (0, 3, 7, 10)),
    ("maj7", (0, 4, 7, 11)), ("dim", (0, 3, 6)), ("m7b5", (0, 3, 6, 10)), ("dim7", (0, 3, 6, 9)),
    ("sus4", (0, 5, 7)), ("aug", (0, 4, 8)),
]
_MAJOR = (0, 2, 4, 5, 7, 9, 11)
_COLOR_SHAPES = {"7sus4": (0, 5, 7, 10), "sus2": (0, 2, 7)}
_EPS = 1e-6


def beat_q(time: list[int] | tuple[int, int]) -> float:
    """The beat in quarter notes: a dotted quarter in 6/8, 9/8, 12/8; the half in 2/2."""
    n, d = time
    if d == 8 and n % 3 == 0 and n > 3:
        return 1.5
    return 4 / d


def tonic_pc(fifths: int) -> int:
    """The major key's tonic, as a pitch class."""
    return (7 * fifths) % 12


# a hymn in a minor key (set by `accompany` for the track it is making): its home is the relative minor
# of the key signature, its tonic chord minor, its dominant MAJOR (the harmonic minor's V7 → i, as the
# arrangers and Callipari's «Modos ilustrados» write it), its fourth minor, its sixth and seventh flat.
# The scales the runs and walking basses use stay the key signature's (= the natural minor).
_MINOR = contextvars.ContextVar("coralis_minor", default=False)
_NATURAL_MINOR = (0, 2, 3, 5, 7, 8, 10)


def _home(fifths: int) -> int:
    """The tonic of the hymn's key, as a pitch class: the major key's, or its relative minor's."""
    return (tonic_pc(fifths) + (9 if _MINOR.get() else 0)) % 12


def _tq() -> str:
    """The quality of the tonic chord: "m" in a minor key."""
    return "m" if _MINOR.get() else "M"


def _third() -> int:
    """The tonic chord's third, in semitones."""
    return 3 if _MINOR.get() else 4


_PICARDY = contextvars.ContextVar("coralis_picardy", default=False)


def _last_third() -> int:
    """The third of the very last chord: major in a minor hymn with the «tercera de picardía» (as
    «Upper Room» in «Hosanna!» ends: the minor piece closes on the major chord)."""
    return 4 if _PICARDY.get() else _third()


def _home_scale() -> tuple[int, ...]:
    """The scale from the tonic (`_home`): major, or the natural minor."""
    return _NATURAL_MINOR if _MINOR.get() else _MAJOR


def is_minor(data: dict) -> bool:
    """Whether the hymn is in a minor key (`minor_key`)."""
    return minor_key(data)[0]


def minor_key(data: dict) -> tuple[bool, bool]:
    """(minor, picardy written): whether the hymn is in a minor key, and whether it ends on the major chord
    (a «tercera de picardía» written in the hymn: then the piano ends major too). Its ending must say so:
    the bass's last note is the relative minor of the key signature and the last notes sung are that minor
    chord (or a unison on it), or the major one; AND the beginning or the way there too: the hymn begins on
    the minor chord, or the chord before the last is that key's major dominant (V → i, the leading tone
    raised). A hymn that starts in minor and ends in the relative major is a major hymn here."""
    ms = [m for m in data["measures"] if not m.get("silent")]
    voices = {v["id"]: v["notes"] for v in data["voices"] if v["id"] in VOICES}
    sung = [n for ns in voices.values() for n in ns]
    if not ms or not sung or not voices.get("bass"):
        return False, False
    rel = (tonic_pc(ms[-1].get("key", data.get("key", 0))) + 9) % 12
    last_at = max(n["start"] for n in sung)
    pcs = {n["midi"] % 12 for n in sung if n["start"] <= last_at + _EPS < n["start"] + n["dur"] + _EPS}
    low = max(voices["bass"], key=lambda n: n["start"])
    if low["midi"] % 12 != rel or low["start"] + low["dur"] < last_at + _EPS:
        return False, False
    minor_end = pcs <= {rel, (rel + 3) % 12, (rel + 7) % 12}
    major_end = pcs <= {rel, (rel + 4) % 12, (rel + 7) % 12} and (rel + 4) % 12 in pcs
    if not (minor_end or major_end):
        return False, False
    segs = harmony(data)
    if not segs:
        return False, False
    begins = segs[0]["root"] == rel and segs[0]["quality"] in ("m", "m7")
    before = next((s for s in reversed(segs) if s["root"] != rel), None)
    cadence = (before is not None and before["root"] == (rel + 7) % 12 and before["quality"] in ("M", "7")
               and before.get("written", True))
    if begins or (cadence and minor_end):
        return True, major_end
    return False, False

def name_chord(pcs: set[int], bass_pc: int | None) -> tuple[int, str, tuple] | None:
    """(root, quality, intervals) of the chord these pitch classes make; None with fewer than 3.
    The shape that holds the most of them wins; then the fewest notes missing; then the bass as root."""
    if len(pcs) < 3:
        return None
    best, best_score = None, None
    for root in sorted(pcs):
        for q, shape in _SHAPES:
            tones = {(root + i) % 12 for i in shape}
            held, missing, extra = len(pcs & tones), len(tones - pcs), len(pcs - tones)
            if held < 3:
                continue
            score = (extra, missing, root != bass_pc, _SHAPES.index((q, shape)))
            if best_score is None or score < best_score:
                best, best_score = (root, q, shape), score
    return best


def _diatonic(fifths: int) -> list[tuple[int, str, tuple]]:
    """The chords of the key, most usual first: I, V, IV, vi, ii, V7, iii (in a minor key: i, V, iv, ♭VI,
    ♭VII, V7, ♭III, with the major dominant)."""
    if _MINOR.get():
        t = _home(fifths)
        d = lambda k: (t + k) % 12
        return [(d(0), "m", (0, 3, 7)), (d(7), "M", (0, 4, 7)), (d(5), "m", (0, 3, 7)), (d(8), "M", (0, 4, 7)),
                (d(10), "M", (0, 4, 7)), (d(7), "7", (0, 4, 7, 10)), (d(3), "M", (0, 4, 7))]
    t = tonic_pc(fifths)
    deg = lambda k: (t + _MAJOR[k]) % 12
    return [(deg(0), "M", (0, 4, 7)), (deg(4), "M", (0, 4, 7)), (deg(3), "M", (0, 4, 7)),
            (deg(5), "m", (0, 3, 7)), (deg(1), "m", (0, 3, 7)), (deg(4), "7", (0, 4, 7, 10)),
            (deg(2), "m", (0, 3, 7))]


def _infer(pcs: set[int], fifths: int, prev) -> tuple | None:
    """A unison or a two-note passage: the chord of the key that holds those notes (the one before
    if it still fits)."""
    if not pcs:
        return prev
    fits = lambda c: pcs <= {(c[0] + i) % 12 for i in c[2]}
    if prev is not None and fits(prev):
        return prev
    return next((c for c in _diatonic(fifths) if fits(c)), prev)


def _sounding(voices: dict, t: float, until: float) -> list[tuple[str, int]]:
    """(voice, midi) of the notes sounding at t; when none sounds right then, the first ones that
    start before `until` (a pickup off the beat)."""
    now = [(v, n["midi"]) for v, ns in voices.items() for n in ns
           if n["start"] <= t + _EPS < n["start"] + n["dur"]]
    if now:
        return now
    later = [(n["start"], v, n["midi"]) for v, ns in voices.items() for n in ns if t < n["start"] < until - _EPS]
    if not later:
        return []
    first = min(s for s, _, _ in later)
    return [(v, m) for s, v, m in later if abs(s - first) < _EPS]


def harmony(data: dict) -> list[dict]:
    """The chord of every beat, joined while it does not change: [{start, end, root, quality,
    shape, bass (midi or None), written (bool: the voices make it, not inferred)}]."""
    voices = {v["id"]: v["notes"] for v in data["voices"] if v["id"] in VOICES}
    segs: list[dict] = []
    prev = None
    for m in data["measures"]:
        if m["silent"]:
            continue
        b = beat_q(m["time"])
        fifths = m.get("key", data.get("key", 0))
        t = m["start"]
        while t < m["start"] + m["length"] - _EPS:
            end = min(t + b, m["start"] + m["length"])
            here = _sounding(voices, t, end)
            if here:
                pcs = {x % 12 for _, x in here}
                bass = min((x for v, x in here if v == "bass"), default=min(x for _, x in here))
                chord = name_chord(pcs, bass % 12)
                written = chord is not None
                if chord is None:
                    chord = _infer(pcs, fifths, prev)
                if chord is not None:
                    last = segs[-1] if segs else None
                    if (last and abs(last["end"] - t) < _EPS and last["root"] == chord[0]
                            and last["quality"] == chord[1] and (last["bass"] or 0) % 12 == bass % 12):
                        last["end"] = end
                    else:
                        segs.append({"start": t, "end": end, "root": chord[0], "quality": chord[1],
                                     "shape": chord[2], "bass": bass, "written": written})
                    prev = chord
            t = end
    return segs


def chord_tones(seg: dict) -> set[int]:
    return {(seg["root"] + i) % 12 for i in seg["shape"]}


# ---------------------------------------------------------------- the piano notes, by style
def _note(start, dur, midi, vel, hand: str | None = None) -> dict:
    """A piano note; `hand` (rh/lh) says on which staff the score writes it (else by its height)."""
    n = {"start": round(start, 6), "dur": round(max(dur, 0.05), 6), "midi": int(midi), "vel": round(vel, 3)}
    if hand:
        n["hand"] = hand
    return n


def _below(pcs: set[int], top: int, count: int, floor: int = 48) -> list[int]:
    """`count` chord tones right under `top` (close position), never under `floor`."""
    out, x = [], top - 1
    while len(out) < count and x >= floor:
        if x % 12 in pcs:
            out.append(x)
        x -= 1
    return out


def _melody_at(notes: list[dict], t: float) -> int | None:
    here = [n["midi"] for n in notes if n["start"] <= t + _EPS < n["start"] + n["dur"]]
    return max(here) if here else None


def _bass_for(seg: dict) -> int:
    """The bass note of the segment (the written bass, else the root around C3)."""
    if seg["bass"] is not None:
        return seg["bass"]
    return 43 + (seg["root"] - 43) % 12   # between G2 and F#3


def _bass_octave(b: int) -> list[int]:
    return [b, b - 12] if b - 12 >= 36 else [b]   # nothing under C2: it only rumbles


def style_hymn(data: dict, segs: list[dict], melody: bool = True, variant: int = 1) -> list[dict]:
    voices = {v["id"]: v["notes"] for v in data["voices"] if v["id"] in VOICES}
    vel = {"soprano": 0.95, "alto": 0.62, "tenor": 0.62, "bass": 0.8}
    out = []
    for v, ns in voices.items():
        for n in ns:
            if v == "bass":
                for k, x in enumerate(_bass_octave(n["midi"])):
                    out.append(_note(n["start"], n["dur"], x, vel[v] if k == 0 else 0.55, "lh"))
            else:
                out.append(dict(_note(n["start"], n["dur"], n["midi"], vel[v], "lh" if v == "tenor" else "rh"),
                                **({"mel": True} if v == "soprano" else {})))
    return out + _fill_unisons(data, segs)


def _fill_unisons(data: dict, segs: list[dict]) -> list[dict]:
    """Where the voices sing in unison or two parts, the chord the key gives, softly under the melody."""
    sop = next((v["notes"] for v in data["voices"] if v["id"] == "soprano"), [])
    out = []
    for s in segs:
        if s["written"]:
            continue
        top = _melody_at(sop, s["start"]) or 67
        for x in _below(chord_tones(s), top, 3, floor=50):
            out.append(_note(s["start"], s["end"] - s["start"], x, 0.42, "rh" if x >= 60 else "lh"))
    return out


def _led(pcs: set[int], prev: list[int] | None, lo: int = 55, hi: int = 74) -> list[int]:
    """The chord for the right hand, in close position, as near as possible to the previous one: the
    notes the two chords share stay, the others move by the smallest step (no jumps around the
    keyboard: the chords flow, «the melody is the glue»)."""
    pcs = set(pcs)
    size = min(len(pcs), 4)
    cands = []
    for bottom in range(lo, hi):
        if bottom % 12 not in pcs:
            continue
        v, x = [bottom], bottom
        while len(v) < size:
            x += 1
            while x % 12 not in pcs or x % 12 in {y % 12 for y in v}:
                x += 1
            v.append(x)
        if v[-1] <= hi:
            cands.append(v)
    if not cands:
        return _below(pcs, 72, 3, floor=52)
    if not prev:
        return min(cands, key=lambda v: abs(sum(v) / len(v) - 64))
    return min(cands, key=lambda v: (sum(min(abs(a - b) for b in prev) for a in v), abs(sum(v) / len(v) - 64)))


def _melody_or_chords(voices: dict, segs: list[dict], melody: bool, vel: float, lo: int = 55,
                      hi: int = 74) -> list[dict]:
    """The right hand: the melody (and the alto, softer) when asked; else chords that accompany,
    voice-led from one to the next, without doubling what the choir sings."""
    if melody:
        return ([dict(_note(n["start"], n["dur"], n["midi"], 0.95, "rh"), mel=True) for n in voices.get("soprano", [])]
                + [_note(n["start"], n["dur"], n["midi"], 0.55, "rh") for n in voices.get("alto", [])])
    out, prev = [], None
    for s in segs:
        chord = _led(chord_tones(s), prev, lo, hi)
        for x in chord:
            out.append(_note(s["start"], s["end"] - s["start"], x, vel, "rh"))
        prev = chord
    return out


def _bass_line(segs: list[dict], measures: list[dict], passing: bool) -> list[tuple[float, float, int]]:
    """The bass, one note per chord (start, length, midi). With `passing`, when the bass leaps a third
    to the next chord and there is time, the last beat walks there by step (a note of the key)."""
    line = [(s["start"], s["end"] - s["start"], _bass_for(s)) for s in segs]
    if not passing:
        return line
    out = []
    for i, (t, d, b) in enumerate(line):
        nxt = line[i + 1] if i + 1 < len(line) else None
        beat = beat_q(_measure_at(measures, t)["time"])
        if nxt and abs(nxt[0] - (t + d)) < _EPS and d >= 2 * beat - _EPS and 3 <= abs(nxt[2] - b) <= 4:
            key = _measure_at(measures, t).get("key", 0)
            step = 1 if nxt[2] > b else -1
            mid = next((x for x in (b + 2 * step, b + step) if (x - tonic_pc(key)) % 12 in _MAJOR
                        and 0 < abs(x - b) < abs(nxt[2] - b)), None)
            if mid is not None:
                out += [(t, d - beat, b), (t + d - beat, beat, mid)]
                continue
        out.append((t, d, b))
    return out


def _measure_at(measures: list[dict], t: float) -> dict:
    k = 0
    while k + 1 < len(measures) and measures[k + 1]["start"] <= t + _EPS:
        k += 1
    return measures[k] if measures else {"time": [4, 4], "key": 0}


def style_arpeggio(data: dict, segs: list[dict], melody: bool = True, variant: int = 1) -> list[dict]:
    """Variant 1: chords above, the chord broken in eighths below (up and down). 2: the right hand
    higher, the broken chord only rising. 3: calmer, the broken chord in quarter notes."""
    voices = {v["id"]: v["notes"] for v in data["voices"] if v["id"] in VOICES}
    lo, hi = (60, 79) if variant == 2 else (55, 74)
    out = _melody_or_chords(voices, segs, melody, 0.42, lo, hi)
    if data.get("wide"):
        return out + _wide_arpeggio(data, segs, variant)
    for s in segs:
        # eighths; variant 3 one note a beat (a quarter, or a dotted quarter in 6/8)
        step = beat_q(_measure_at(data["measures"], s["start"])["time"]) if variant == 3 else 0.5
        b = _bass_for(s)
        pcs = chord_tones(s)
        ups = [x for x in range(b + 1, b + 20) if x % 12 in pcs][:3]
        tones = [b] + ups
        if variant == 2:
            pattern = [0, 1, 2, 3] if len(tones) == 4 else [0, 1, 2]
        else:
            pattern = [0, 1, 2, 3, 2, 1] if len(tones) == 4 else [0, 1, 2, 1]
        t, k = s["start"], 0
        while t < s["end"] - _EPS:
            x = tones[pattern[k % len(pattern)] % len(tones)]
            while x > 62:   # the left hand stays under the right
                x -= 12
            first = k == 0
            out.append(_note(t, min(step, s["end"] - t), x, 0.62 if first else 0.42, "lh"))
            if first and b - 12 >= 31:
                out.append(_note(t, s["end"] - t, b - 12, 0.45, "lh"))   # a low root under the whole chord
            t += step
            k += 1
    return out


def _climb(data: dict, sus: bool = False) -> int:
    """Into every stanza (after the introduction and each interlude) the bass climbs by step to the note
    the choir's bass comes in on, under that chord's dominant held in the right hand: into I, 5 – 6 – 7
    → 1 under V7 (in B♭: F – F/G – F/A → B♭); into a pickup on V (all on the fifth, «Sublime gracia»),
    2 – 3 – ♯4 → 5 under II7. Only where the choir comes in on I, IV or V, after at least two silent
    beats (up to three). Returns how many entries it changed."""
    ms = data["measures"]
    piano = data["voices"][-1]["notes"]
    sung = _sung(data)
    voices = {v["id"]: v["notes"] for v in data["voices"] if v["id"] in VOICES}
    done = 0
    for k in data.get("stanzas") or []:
        if not 0 <= k < len(ms):
            continue
        entry = next((a for a, _z in sung if a >= ms[k]["start"] - _EPS), None)
        if entry is None:
            continue
        m = _measure_at(ms, entry)
        beat = beat_q(m["time"])
        tonic = _home(_key_at(ms, entry, data.get("key", 0)))
        now = [n["midi"] for v in voices.values() for n in v if n["start"] <= entry + _EPS < n["start"] + n["dur"]]
        bass = [n["midi"] for n in voices.get("bass", []) if abs(n["start"] - entry) < _EPS]
        if not now:
            continue
        # the note the choir's bass comes in on (without the basses: the chord I, V or IV the voices fit)
        pcs = {x % 12 for x in now}
        goal = next((g for g in ([bass[0] % 12] if bass else [tonic, (tonic + 7) % 12, (tonic + 5) % 12])
                     if (g - tonic) % 12 in (0, 5, 7) and pcs <= {g, (g + 3) % 12, (g + 4) % 12, (g + 7) % 12}), None)
        if goal is None:
            continue
        before = max((z for a, z in sung if a < entry - _EPS), default=None)
        a = entry - 3 * beat
        if before is not None:
            a = max(a, before)
        a = entry - int((entry - a + _EPS) // beat) * beat
        beats = round((entry - a) / beat)
        if beats < 2 or a < -_EPS:
            continue
        low = [n["midi"] for n in piano if n.get("hand") == "lh" and abs(n["start"] - entry) < _EPS
               and n["midi"] % 12 == goal and 38 <= n["midi"] <= 55]
        top = max(low) if low else 43 + (goal - 43) % 12
        steps = [top - 5, top - 3, top - 1][-beats:]   # (the major scale up to it: 5 6 7 → 1 of the goal)
        five = (goal + 7) % 12   # its dominant: V7 into I, II7 («preparación de segunda») into V, I7 into IV
        keep = [n for n in piano if not (a - _EPS <= n["start"] < entry - _EPS)]
        for n in keep:
            if n["start"] < a - _EPS and n["start"] + n["dur"] > a + _EPS:
                n["dur"] = round(a - n["start"], 6)
        for i, x in enumerate(steps):
            t = round(a + i * beat, 6)
            pcs = _dominant_sus(five) if sus and i == 0 and beats == 3 else _dominant(five)
            keep += [_note(t, beat, y, 0.4, "rh") for y in _voicing(pcs, 72, 3)]
            keep.append(_note(t, beat, x, 0.5 + 0.04 * i, "lh"))
        piano[:] = keep
        done += 1
    return done


def _wide_arpeggio(data: dict, segs: list[dict], variant: int = 1) -> list[dict]:
    """The left hand broken wide, over more than an octave, as the arrangements do it: the bass low
    (C2–B2), then the fifth, the octave and the tenth (1-5-8-10 in root position), up and back down;
    the bass rings under the whole chord (as with the pedal). Variant 2 only rising, 3 in beats."""
    out = []
    for s in segs:
        beat = beat_q(_measure_at(data["measures"], s["start"])["time"])
        step = beat if variant == 3 else 0.5
        pcs = chord_tones(s)
        b = 36 + (_bass_for(s) - 36) % 12
        tones = [b]
        for gap in (6, 3, 3):
            x = next((y for y in range(tones[-1] + gap, tones[-1] + gap + 12) if y % 12 in pcs), None)
            if x is None or x > 64:
                break
            tones.append(x)
        n = len(tones)
        pattern = list(range(n)) if variant == 2 else list(range(n)) + list(range(n - 2, 0, -1))
        t, k = s["start"], 0
        while t < s["end"] - _EPS:
            i = pattern[k % len(pattern)]
            dur = s["end"] - t if k == 0 else min(step, s["end"] - t)
            out.append(_note(t, dur, tones[i], 0.6 if k == 0 else 0.4 if i else 0.48, "lh"))
            t += step
            k += 1
    return out


def style_sustained(data: dict, segs: list[dict], melody: bool = True, variant: int = 1) -> list[dict]:
    """Variant 1: chords held, the bass in octaves. 2: the right hand higher and the bass walking by
    step between chords a third apart. 3: the chord struck again, softly, on every beat (a calm pulse)."""
    voices = {v["id"]: v["notes"] for v in data["voices"] if v["id"] in VOICES}
    sop = voices.get("soprano", [])
    lo, hi = (60, 79) if variant == 2 else (55, 74)
    if melody:
        out = [dict(_note(n["start"], n["dur"], n["midi"], 0.9, "rh"), mel=True) for n in sop]
        for s in segs:
            top = _melody_at(sop, s["start"]) or 67
            for x in _below(chord_tones(s), top, 3, floor=50):
                out.append(_note(s["start"], s["end"] - s["start"], x, 0.45, "rh" if x >= 57 else "lh"))
    elif variant == 3:
        out, prev = [], None
        for s in segs:
            chord = _led(chord_tones(s), prev, lo, hi)
            beat = beat_q(_measure_at(data["measures"], s["start"])["time"])
            t = s["start"]
            while t < s["end"] - _EPS:
                d = min(beat, s["end"] - t)
                for x in chord:
                    out.append(_note(t, d, x, 0.5 if t == s["start"] else 0.36, "rh"))
                t += beat
            prev = chord
    else:
        out = _melody_or_chords(voices, segs, False, 0.5, lo, hi)
    for t, d, b in _bass_line(segs, data["measures"], variant == 2):
        for k, x in enumerate(_bass_octave(b)):
            out.append(_note(t, d, x, 0.62 if k == 0 else 0.5, "lh"))
    return out


def style_alternating(data: dict, segs: list[dict], melody: bool = True, variant: int = 1) -> list[dict]:
    """«Alternando», as choral arrangers write it under a soloist, a unison or a light stanza: the left
    hand strikes the bass alone on the downbeat and holds it; the right hand comes in an eighth later and
    alternates in eighths a single low note of the chord and two notes of the chord above it (low – pair –
    low – pair…). Variant 1: the bass held the whole measure; 2: the bass walks (half note, then the fifth
    or the step into the next bass on the last beat); 3: lighter, the pair alone on every beat after the first."""
    voices = {v["id"]: v["notes"] for v in data["voices"] if v["id"] in VOICES}
    sop = voices.get("soprano", [])
    out = [dict(_note(n["start"], n["dur"], n["midi"], 0.9, "rh"), mel=True) for n in sop] if melody else []
    measures = data["measures"]
    step = 1.0 if variant == 3 else 0.5
    for i, s in enumerate(segs):
        b = _bass_for(s)
        nxt = segs[i + 1] if i + 1 < len(segs) and abs(segs[i + 1]["start"] - s["end"]) < _EPS else None
        # the left hand: the bass alone on every measure (or chord) start, low
        t = s["start"]
        while t < s["end"] - _EPS:
            m = _measure_at(measures, t)
            bar_end = m["start"] + m["length"] if m["length"] else s["end"]
            z = min(s["end"], bar_end)
            if z <= t + _EPS:
                z = s["end"]
            low = 36 + (b - 36) % 12   # always low (C2–B2): the bass alone under the right hand
            beat = beat_q(m["time"])
            if variant == 2 and z - t >= 3 * beat - _EPS:
                walk_at = z - beat
                out.append(_note(t, walk_at - t, low, 0.62, "lh"))
                if nxt is not None and abs(z - s["end"]) < _EPS:
                    goal = 36 + (_bass_for(nxt) - 36) % 12
                    while goal - low > 7:
                        goal -= 12
                    while low - goal > 7:
                        goal += 12
                    scale = {(tonic_pc(m.get("key", 0)) + i) % 12 for i in _MAJOR}
                    side = -1 if goal > low else 1   # the scale step next to the goal, on the side we come from
                    x = next((goal + side * j for j in (1, 2) if (goal + side * j) % 12 in scale), goal + side * 2)
                    if goal == low or x < 31:
                        x = low + 7
                else:
                    x = low + 7
                out.append(_note(walk_at, z - walk_at, x, 0.5, "lh"))
            else:
                out.append(_note(t, z - t, low, 0.62, "lh"))
            t = z
    # the right hand, on the measure's own grid (it does not start again at every chord): silent on the
    # downbeat (the bass alone), then the low note between beats and the pair on the beat
    starts = sorted({round(m["start"], 6) for m in measures})
    for s in segs:
        pcs = chord_tones(s)
        u = s["start"]
        m = _measure_at(measures, u)
        k = int(round((u - m["start"]) / step))
        u = m["start"] + k * step
        if u < s["start"] - _EPS:
            u += step
        while u < s["end"] - _EPS:
            m = _measure_at(measures, u)
            pos = int(round((u - m["start"]) / step))
            d = min(step, s["end"] - u)
            if pos == 0 or round(u, 6) in starts:
                u += step
                continue
            top = min([n["midi"] for n in sop if n["start"] < u + d - _EPS and n["start"] + n["dur"] > u + _EPS],
                      default=77)
            ceiling = min(74, top - 3) if melody else min(74, top + 2)   # under the tune
            single = next((x for x in range(57, 66) if x % 12 in pcs), 57)
            pair = [x for x in range(single + 1, single + 13) if x % 12 in pcs][:2]
            while pair and max(pair) > ceiling and single - 12 >= 50:
                single -= 12
                pair = [x for x in range(single + 1, single + 13) if x % 12 in pcs][:2]
            if variant == 3 or pos % 2 == 0:
                for x in pair:
                    out.append(_note(u, d, x, 0.44, "rh"))
            else:
                out.append(_note(u, d, single, 0.4, "rh"))
            u += step
    return out


def style_marked(data: dict, segs: list[dict], melody: bool = True, variant: int = 1) -> list[dict]:
    """«Bajo marcado», the left hand of choral arrangers when the choir sings out: the bass struck low and
    held, and over it, after an eighth's rest, eighths climbing the chord (fifth, octave, tenth) to a
    longer note (𝄾 ♪ ♪ ♩ in each half of a 4/4 measure); the right hand the chord on every beat.
    Variant 2: the right hand higher; 3: the right hand only where the chord changes (lighter)."""
    voices = {v["id"]: v["notes"] for v in data["voices"] if v["id"] in VOICES}
    lo, hi = (60, 79) if variant == 2 else (55, 74)
    measures = data["measures"]
    if melody:
        out = _melody_or_chords(voices, segs, True, 0.45, lo, hi)
    elif variant == 3:
        out = _melody_or_chords(voices, segs, False, 0.42, lo, hi)
    else:
        out, prev = [], None
        for s in segs:
            chord = _led(chord_tones(s), prev, lo, hi)
            beat = beat_q(_measure_at(measures, s["start"])["time"])
            t = s["start"]
            while t < s["end"] - _EPS:
                d = min(beat, s["end"] - t)
                m = _measure_at(measures, t)
                strong = abs(t - m["start"]) < _EPS
                for x in chord:
                    out.append(_note(t, d, x, 0.5 if strong else 0.42, "rh"))
                t += beat
            prev = chord
    for s in segs:
        pcs = chord_tones(s)
        b = 36 + (_bass_for(s) - 36) % 12   # low: C2–B2
        for a, d, _first in _pieces(s, measures):
            out.append(_note(a, d, b, 0.62, "lh"))
            if d < 1.5 - _EPS:   # a chord on each beat: the bass walks in quarter notes, no figure
                continue
            ups = [x for x in range(b + 5, b + 18) if x % 12 in pcs][:3]   # fifth, octave, tenth
            t, i = a + 0.5, 0
            while t < a + d - _EPS and ups:
                last = i == len(ups) - 1 or t + 0.5 >= a + d - _EPS
                dur = (a + d - t) if last else 0.5
                out.append(_note(t, dur, ups[min(i, len(ups) - 1)], 0.44, "lh"))
                if last:
                    break
                t += 0.5
                i += 1
    return out


# the pianist's bass, measured in 40 more arrangements (Voces reunidas and Revive, 2026-12-07): an inverted chord
# shorter than this many quarters takes its root; one chord in _P_ALT that alternates goes root – octave; a
# repeated bass under a new chord goes to the octave one time in _P_REP. Bass moves by step 28 % → 20 % (pianists
# 16 %), by octave 5 % → 12 % (pianists 12 %).
_P_INV, _P_ALT, _P_REP = 2.0, 3, 2


def style_pianist(data: dict, segs: list[dict], melody: bool = True, variant: int = 1) -> list[dict]:
    """«Como un pianista»: what the pianists of 30 arrangements for choir and piano do under the choir,
    measured note by note (2026-12-07, «0001 con acompañamiento», mostly men's quartets). The left hand is
    calm (0.66 notes a beat against 1.9 for a running arpeggio): ONE bass note at each strong point (half a
    measure in 4/4, the measure in 3/4, the dotted beat in 6/8) or where the chord changes, held; while a
    chord lasts it goes root – fifth (they repeat the bass 33 %, leap a fourth or fifth 29 %, move by step
    23 %); in octaves only now and then (18 %): at the start of each stanza and on its last chord. The right
    hand holds the chord, voice-led, and leaves out the note the top voice is singing (they double it only
    27 % of the time; the singers carry the tune). Variant 2: the bass in octaves throughout (fuller);
    3: no root – fifth, one bass a chord (the quietest). With the melody, it plays the tune with two chord
    tones under it."""
    voices = {v["id"]: v["notes"] for v in data["voices"] if v["id"] in VOICES}
    measures = data["measures"]
    lo, hi = (60, 79) if variant == 2 else (55, 74)
    sung = [n for ns in voices.values() for n in ns]
    out = []
    if melody:
        sop = voices.get("soprano", [])
        out = [dict(_note(n["start"], n["dur"], n["midi"], 0.9, "rh"), mel=True) for n in sop]
        for s in segs:
            top = _melody_at(sop, s["start"]) or 67
            out += [_note(s["start"], s["end"] - s["start"], x, 0.42, "rh") for x in _below(chord_tones(s), top, 2, floor=52)]
    else:
        prev = None
        for s in segs:
            pcs = chord_tones(s)
            top = max((n["midi"] for n in sung if n["start"] <= s["start"] + _EPS < n["start"] + n["dur"]), default=None)
            if top is not None and len(pcs - {top % 12}) >= 2:
                pcs = pcs - {top % 12}   # the singers have that note: the piano gives the rest of the chord
            chord = _led(pcs, prev, lo, hi)
            out += [_note(s["start"], s["end"] - s["start"], x, 0.4, "rh") for x in chord]
            prev = chord
    # where an octave goes: the first chord of every stanza and the last one
    firsts = {round(measures[k]["start"], 6) for k in (data.get("stanzas") or [0]) if k < len(measures)}
    lasts = {round(measures[k]["start"] + measures[k]["length"], 6) for k in _stanza_ends(measures)}
    alternating = repeats = 0
    prev_bass = None
    for j, s in enumerate(segs):
        pcs = chord_tones(s)
        b = _bass_for(s)
        if b % 12 != s["root"] % 12 and s["end"] - s["start"] < _P_INV - _EPS and not s.get("six4"):
            # a short inverted chord (the singers' bass passing by step): the pianists play its root, they walk
            # by step much less than the sung bass does (16 % of their bass moves against 29 %; 40 arrangements)
            b = s["root"] % 12 + 36
        while b > 52:
            b -= 12
        while b < 40:
            b += 12
        fifth_pc = (s["root"] + 7) % 12
        alt = None
        if variant != 3 and fifth_pc in pcs and fifth_pc != b % 12:
            alt = next((x for x in range(b - 7, b) if x % 12 == fifth_pc and x >= 36), None) or \
                  next((x for x in range(b + 1, b + 8) if x % 12 == fifth_pc), None)
            nxt = segs[j + 1] if j + 1 < len(segs) and segs[j + 1]["start"] <= s["end"] + _EPS else None
            if alt is not None and nxt is not None and _bass_for(nxt) % 12 == fifth_pc:
                # the fifth is the next chord's bass (I → V): not played ahead of it; the bass an octave away
                alt = b - 12 if b - 12 >= 33 else b + 12
            elif alt is not None and len(_pieces(s, measures)) > 1:
                # one chord in four that alternates goes root – octave instead of root – fifth (the pianists
                # leap a fifth about three times as often as an octave: 32 % and 7-14 % of their bass moves)
                alternating += 1
                if alternating % _P_ALT == 0:
                    alt = b - 12 if b - 12 >= 33 else b + 12
        last = any(s["start"] < e - _EPS and s["end"] >= e - _EPS for e in lasts)
        pieces = _pieces(s, measures)
        whole = any(s["start"] <= m["start"] + _EPS and s["end"] >= m["start"] + m["length"] - _EPS for m in measures
                    if m["length"] and s["start"] < m["start"] + m["length"] and m["start"] < s["end"])
        if variant != 3 and len(pieces) > 1 and whole and any(s["start"] + _EPS < n["start"] < s["end"] - _EPS for n in sung):
            # a chord that fills the measure while the choir moves over it: the pianists hold one bass (12-18 % of
            # their measures under the choir against 6-9 % here; scanned songbooks and «Voces reunidas», 2026-12-15).
            # Where the choir holds too, the bass goes on root – fifth: one of the two keeps the music moving
            held = []
            for a, d, first in pieces:
                if held and _measure_at(measures, a) is _measure_at(measures, held[-1][0]):
                    held[-1] = (held[-1][0], held[-1][1] + d, held[-1][2])
                else:
                    held.append((a, d, first))
            pieces = held
            alt = None
        if variant != 3 and prev_bass is not None and prev_bass == b:
            # the bass would strike the same note again under a new chord: every other time an octave away
            # (where the pianists' octave leaps are: chords change every beat or two in a hymn)
            repeats += 1
            if repeats % _P_REP == 0:
                b = b - 12 if b - 12 >= 33 else b + 12
        for i, (a, d, first) in enumerate(pieces):
            x = b if (i % 2 == 0 or alt is None) else alt
            if i == 2 and variant != 3:   # a chord that lasts: its bass again once, an octave away (the pianists: 8 %; more
                # than once bounced in the slow hymns' long chords)
                x = b - 12 if b - 12 >= 33 else b + 12
            out.append(_note(a, d, x, 0.55 if first else 0.45, "lh"))
            prev_bass = x
            octave = variant == 2 or (first and (round(a, 6) in firsts or last))
            if octave and x - 12 >= 33:
                out.append(_note(a, d, x - 12, 0.45, "lh"))
    if variant != 3:
        out = _walk_thirds(out, measures)
    return out


def _walk_thirds(notes: list[dict], measures: list[dict]) -> list[dict]:
    """Where the left hand's bass leaps a third to its next note, its last eighth walks there by step (a note
    of the key in between). The pianists of the scanned songbooks and «Voces reunidas» move the bass by step
    23-34 % of the time; their busiest left-hand measures are mostly quarters with one eighth before the next
    bass (2026-12-15). Only after a note of a beat or more, so the walk never crowds the bass."""
    lh = [n for n in notes if n.get("hand") == "lh"]
    starts = sorted({round(n["start"], 6) for n in lh})
    group = {t: [n for n in lh if abs(n["start"] - t) < _EPS] for t in starts}
    added = []
    for t, u in zip(starts, starts[1:]):
        here, nxt = group[t], group[u]
        if not all(abs(n["start"] + n["dur"] - u) < _EPS for n in here):
            continue   # the bass stops before the next one (a rest, a held note): nothing to walk
        m = _measure_at(measures, t)
        if u - t < beat_q(m["time"]) - _EPS or u - t < 1 - _EPS:
            continue
        low, goal = min(n["midi"] for n in here), min(n["midi"] for n in nxt)
        if not 3 <= abs(goal - low) <= 4:
            continue
        key = _measure_at(measures, u - 0.5).get("key", 0)
        step = 1 if goal > low else -1
        mid = next((x for x in (low + 2 * step, low + step) if (x - tonic_pc(key)) % 12 in _MAJOR
                    and 0 < abs(x - low) < abs(goal - low)), None)
        if mid is None:
            continue
        lowest = min(here, key=lambda n: n["midi"])
        for n in here:
            n["dur"] = u - 0.5 - n["start"]
        added.append(dict(lowest, start=u - 0.5, dur=0.5, midi=mid, vel=min(lowest.get("vel", 0.45), 0.42)))
    return notes + added


def _modern_hits(d: float, comp: bool, beats_in: float, variant: int) -> list[float]:
    """Where the right hand strikes the chord inside one piece of `d` quarters (from the piece's start).
    4/4 (a half measure): ♩ ♪ ♪; 3/4 (the measure): ♩ ♪ ♪ ♩; 6/8 (a dotted beat): ♩ ♪. Variant 2: every
    eighth; 3: on the beats only."""
    if variant == 2:
        return [k * 0.5 for k in range(int(d / 0.5 + _EPS))] or [0.0]
    if variant == 3:
        step = 1.5 if comp else 1.0
        return [k * step for k in range(int(d / step + _EPS))] or [0.0]
    if comp:
        pat = [0.0, 1.0]
    elif beats_in >= 3 - _EPS:
        pat = [0.0, 1.0, 1.5, 2.0]
    else:
        pat = [0.0, 1.0, 1.5]
    return [x for x in pat if x < d - _EPS] or [0.0]


def style_modern(data: dict, segs: list[dict], melody: bool = True, variant: int = 1) -> list[dict]:
    """«Alabanza moderna»: what the pianists of the newer praise arrangements play under the choir (Revive
    musical 1-7, Hosanna; measured 2026-12-07): busier than a hymn pianist (left hand 1.1 notes a beat,
    right hand 1.3, against 0.7 and 0.8), the chord struck in a rhythm (♩ ♪ ♪ in each half of a 4/4
    measure) and the bass in octaves on the strong beat with one eighth before the next (♩. ♪: the fifth,
    or the octave above). The right hand leaves out the note the top voice is singing, as in «Como un
    pianista». Variant 2: the right hand in eighths (fuller); 3: chords on the beats (lighter)."""
    voices = {v["id"]: v["notes"] for v in data["voices"] if v["id"] in VOICES}
    measures = data["measures"]
    sop = voices.get("soprano", [])
    sung = [n for ns in voices.values() for n in ns]
    out, prev, last_low, repeats, alternating = [], None, None, 0, 0
    for s in segs:
        pcs = chord_tones(s)
        b = _bass_for(s)
        if b % 12 != s["root"] % 12 and s["end"] - s["start"] < _P_INV - _EPS and not s.get("six4"):
            b = s["root"] % 12 + 36
        while b > 55:
            b -= 12
        while b < 44:
            b += 12
        low = [b, b - 12]   # the bass in octaves (E1 at the lowest)
        if last_low is not None and min(low) == last_low:
            # the same bass under a new chord: every other time only its upper octave (the pianists' octave leaps)
            repeats += 1
            if repeats % 2 == 1 and len(low) > 1:
                low = [b]
        fifth = _tone_above(b, pcs, 5, 8)
        pieces = _pieces(s, measures)
        if len(pieces) > 1:
            alternating += 1
        for j, (t, d, first) in enumerate(pieces):
            m = _measure_at(measures, t)
            comp = _compound(m["time"])
            beats_in = round(_group_q(m) / (1.5 if comp else beat_q(m["time"])), 3) if not comp else 1
            if j == 1 and alternating % 2 == 0 and len(low) > 1:
                low = [b]   # a chord that lasts: its bass again an octave up (the pianists' octave leaps, 12 %)
            # left hand: the bass (in octaves) held, and one eighth before the next piece; while a chord lasts,
            # its second piece also the fifth on the beat between (♩ ♪ ♪: the pianists' left hand moves)
            head = d - 0.5 if d >= 1.5 - _EPS else d
            for k, x in enumerate(low):
                out.append(_note(t, head if first or d < 2 - _EPS else 1, x, 0.58 if first and k == 0 else 0.48, "lh"))
            if not first and d >= 2 - _EPS and fifth is not None:
                out.append(_note(t + 1, head - 1, fifth, 0.4, "lh"))
            if head < d - _EPS:
                out.append(_note(t + head, d - head, fifth if fifth is not None else b + 12, 0.42, "lh"))
            last_low = min(low)
            # right hand: the chord in a rhythm; where the choir only holds (the end of a phrase) it holds too
            hits = _modern_hits(d, comp, beats_in, variant)
            if not any(t + _EPS < n["start"] < t + d - _EPS for n in sung) and \
                    any(n["start"] < t + d - _EPS and n["start"] + n["dur"] >= t + d - _EPS for n in sop):
                hits = [0.0]
            for i, h in enumerate(hits):
                a = t + h
                e = (hits[i + 1] if i + 1 < len(hits) else d) - h
                if melody:
                    top = _melody_at(sop, a)
                    if top is None:
                        continue
                    chord = _below(pcs, top, 2, floor=52)
                else:
                    here = [n["midi"] for n in sung if n["start"] <= a + _EPS < n["start"] + n["dur"]]
                    # the first stroke leaves the sung top note to the singers; the others take the whole chord,
                    # never above the top voice (the pianists double the tune inside the chord a third of the time)
                    use = pcs - {max(here) % 12} if here and h < _EPS and len(pcs - {max(here) % 12}) >= 2 else pcs
                    chord = _led(use, prev, 57, 76)
                    if here and h > _EPS:
                        chord = [x for x in chord if x <= max(here)] or chord
                    prev = chord
                vel = 0.46 if h < _EPS and first else 0.4 if h < _EPS else 0.33
                out += [_note(a, e, x, vel, "rh") for x in chord]
    if melody:
        out += [dict(_note(n["start"], n["dur"], n["midi"], 0.9, "rh"), mel=True) for n in sop]
    return out


_STYLE_FN = {"himno": style_hymn, "arpegio": style_arpeggio, "sostenido": style_sustained,
             "alternando": style_alternating, "marcado": style_marked, "pianista": style_pianist,
             "moderno": style_modern}


# ---------------------------------------------------------------- a pianist's figures, stanza by stanza
FIGURE_ROLES = {"light": "Ligera", "pulse": "Con pulso", "full": "Llena"}


def _compound(time) -> bool:
    return int(time[1]) == 8 and int(time[0]) % 3 == 0


def _group_q(m: dict) -> float:
    """The span one left-hand figure covers: a dotted beat in 6/8, 9/8, 12/8; half a measure in 4/4;
    the whole measure in 3/4 and 2/4."""
    time = m["time"]
    if _compound(time):
        return 1.5
    beat = beat_q(time)
    return 2 * beat if int(time[0]) == 4 else m["length"] or beat


def _pieces(s: dict, measures: list[dict]):
    """The chord cut where each figure starts again (start, length, first piece of the chord)."""
    out, t = [], s["start"]
    while t < s["end"] - _EPS:
        m = _measure_at(measures, t)
        g = _group_q(m)
        nxt = m["start"] + (int((t - m["start"]) / g + _EPS) + 1) * g
        nxt = min(nxt, m["start"] + m["length"], s["end"]) if m["length"] else min(nxt, s["end"])
        if nxt <= t + _EPS:
            nxt = s["end"]
        out.append((t, nxt - t, t == s["start"]))
        t = nxt
    return out


def _tone_above(b: int, pcs: set[int], lo: int, hi: int) -> int | None:
    return next((x for x in range(b + lo, b + hi + 1) if x % 12 in pcs), None)


def _figure_notes(s: dict, measures: list[dict], role: str, prev: list[int] | None, rh: bool) -> tuple[list[dict], list[int]]:
    """What a pianist plays under the choir for one chord. «light» (first stanza): the left hand
    bass – fifth in eighths and then the tenth held (1-5-10 rising in 6/8), the right hand only the
    chord, soft, when it changes. «pulse» (the stanzas in between): the right hand in eighths, the top
    note on the beat and the inner ones between (in 6/8 the chord broken over and over), the left
    hand holding bass and octave. «full» (the last stanza): chords struck on every beat, the bass in
    octaves with a dotted rhythm (♩. ♪), in 6/8 ♩ ♪."""
    pcs = chord_tones(s)
    b = _bass_for(s)
    while b > 55:
        b -= 12
    if role == "light":   # the open figure 1-5-10 stays under the right hand
        while b + 16 > 64 and b - 12 >= 36:
            b -= 12
    fifth = _tone_above(b, pcs, 5, 8) or b + 7
    tenth = _tone_above(b, pcs, 14, 17) or b + 12
    chord = _led(pcs, prev, 57, 76)
    out = []
    for t, d, first in _pieces(s, measures):
        comp = _compound(_measure_at(measures, t)["time"])
        if role == "light":
            out.append(_note(t, d, b, 0.55 if first else 0.48, "lh"))
            if d >= 1 - _EPS:
                out.append(_note(t + 0.5, d - 0.5, fifth, 0.36, "lh"))
                if d >= 1.5 - _EPS:
                    out.append(_note(t + 1, d - 1, tenth, 0.36, "lh"))
            if rh and first:
                out += [_note(t, s["end"] - t, x, 0.32, "rh") for x in chord]
        elif role == "pulse":
            for k, x in enumerate(_bass_octave(b + 12 if b + 12 <= 55 else b)):
                out.append(_note(t, d, x, 0.52 if k == 0 else 0.42, "lh"))
            if rh:
                top, inner = chord[-1], chord[:-1]
                u = 0
                while u < d - _EPS:
                    e = min(0.5, d - u)
                    if comp:
                        x = (chord[0], chord[-1], chord[1 % len(chord)])[int(round(u / 0.5)) % 3]
                        out.append(_note(t + u, e, x, 0.4 if u < _EPS else 0.32, "rh"))
                    elif int(round(u / 0.5)) % 2 == 0:
                        out.append(_note(t + u, e, top, 0.4, "rh"))
                    else:
                        out += [_note(t + u, e, x, 0.28, "rh") for x in inner]
                    u += 0.5
        else:   # full
            low = _bass_octave(b + 12 if b + 12 <= 50 else b)
            head = 1.0 if comp else min(1.5, d)
            if d < 2 - _EPS and not comp:
                head = d
            for k, x in enumerate(low):
                out.append(_note(t, head, x, 0.6 if k == 0 else 0.5, "lh"))
            if head < d - _EPS:
                out.append(_note(t + head, min(0.5, d - head), fifth if fifth - 12 < low[-1] else fifth - 12, 0.42, "lh"))
                if head + 0.5 < d - _EPS:
                    out.append(_note(t + head + 0.5, d - head - 0.5, b, 0.45, "lh"))
            if rh:
                beat = 1.5 if comp else beat_q(_measure_at(measures, t)["time"])
                u = 0
                while u < d - _EPS:
                    e = min(beat, d - u)
                    out += [_note(t + u, e, x, 0.44 if u < _EPS and first else 0.36, "rh") for x in chord]
                    u += beat
    return out, chord


def _figure_roles(count: int) -> list[str]:
    if count <= 1:
        return ["light"]
    return ["light"] + ["pulse"] * (count - 2) + ["full"]


def _figures(piano: list[dict], data: dict, segs: list[dict], ends: list[int], melody: bool) -> list[dict]:
    """Under the choir the piano changes its figure from stanza to stanza (`_figure_notes`), as the
    pianists of the arrangements do: light in the first one, a pulse in the ones between, full in the
    last one. The runs at phrase ends stay; with the melody in the piano, only the left hand changes."""
    measures = data["measures"]
    starts = data.get("stanzas") or [0]
    count = min(len(starts), len(ends))
    if not count:
        return piano
    roles = _figure_roles(count)
    out = piano
    for i in range(count):
        a = measures[starts[i]]["start"]
        z = measures[ends[i]]["start"] + measures[ends[i]]["length"]
        keep = lambda n: (n.get("fill") or (melody and n.get("hand") != "lh")
                          or not (a - _EPS <= n["start"] < z - _EPS))
        out = [n for n in out if keep(n)]
        made, prev = [], None
        for s in segs:
            if a - _EPS <= s["start"] < z - _EPS:
                notes, prev = _figure_notes(dict(s, end=min(s["end"], z)), measures, roles[i], prev, not melody)
                made += notes
        out += _tagged(made, segs)
    return out


# ---------------------------------------------------------------- the shape of the track
def _stanza_ends(measures: list[dict]) -> list[int]:
    """Index of the last measure of every stanza (the one before each silent measure, and the last)."""
    ends = [k - 1 for k in range(1, len(measures)) if measures[k]["silent"] and not measures[k - 1]["silent"]]
    last = max((k for k, m in enumerate(measures) if not m["silent"]), default=None)
    if last is not None and last not in ends:
        ends.append(last)
    return ends


def _sustain_endings(notes: list[dict], measures: list[dict], ends: list[int], extra: float = 0.0) -> None:
    """A stanza's last measure is padded with rests after its final chord: the chord holds to the bar."""
    for k in ends:
        m = measures[k]
        bar_end = m["start"] + m["length"]
        inside = [n for n in notes if m["start"] - _EPS <= n["start"] < bar_end - _EPS]
        if not inside:
            continue
        last_end = max(n["start"] + n["dur"] for n in inside)
        if last_end >= bar_end - _EPS:
            continue
        for n in notes:
            if abs(n["start"] + n["dur"] - last_end) < _EPS and n["start"] < bar_end:
                n["dur"] = round(bar_end + extra - n["start"], 6)


def _interlude(seg: dict, m: dict) -> list[dict]:
    """A silent measure between stanzas: the stanza's last chord held. The way into the next stanza
    (the dominant, and its own preparation) is added afterwards by `_prepare_entry`."""
    out = []
    pcs = chord_tones(seg)
    for x in _below(pcs, 72, 3, floor=52):
        out.append(_note(m["start"], m["length"], x, 0.45, "rh"))
    for k, x in enumerate(_bass_octave(_bass_for(seg))):
        out.append(_note(m["start"], m["length"], x, 0.55 if k == 0 else 0.45, "lh"))
    return out


# ---------------------------------------------------------------- preparing an entry
# In the tradition many hymn players learnt by ear, the chords of a key have names: «primera» (I),
# «segunda» (V7, the dominant) and «tercera» (IV); the «preparación» of a chord is its own dominant.
# The «preparación de segunda» is then V7/V (II7: B♭7 in A♭ major), the classic way to lead a choir
# in: … II7 → V7 → (the choir sings, on I). It is also how a hymn moves to a new key: the new key's
# own II7 → V7 (to E♭ major from A♭: F7 → B♭7).
def _dominant(root: int) -> tuple[int, ...]:
    """A dominant seventh chord by importance for a three-note right hand: 3rd, 7th, 5th, root."""
    return ((root + 4) % 12, (root + 10) % 12, (root + 7) % 12, root % 12)


def _dominant_sus(root: int) -> tuple[int, ...]:
    """V7sus4: the fourth (the key's tonic) in place of the third, then the seventh and the fifth."""
    return ((root + 5) % 12, (root + 10) % 12, (root + 7) % 12, root % 12)


def _voicing(pcs: tuple[int, ...], top: int = 72, count: int = 3) -> list[int]:
    """The first `count` pitch classes (the ones that matter), each at its highest place under `top`:
    a close position within an octave."""
    out = []
    for pc in pcs[:count]:
        x = top - 1
        while x % 12 != pc:
            x -= 1
        out.append(x)
    return sorted(out)


def _prep_notes(a: float, z: float, fifths: int, beat: float, second: bool, sus: bool = False,
                cad64: bool = False) -> list[dict]:
    """[a, z) filled with the way in to the key of `fifths`: II7 → V7 (the «preparación de segunda»
    and the «segunda») when asked and there are at least two beats, else V7 alone. With `sus`, the
    segunda first suspended (V7sus4: the key's own note held over it) and then resolved, when there
    is a beat for each. With `cad64`, the segunda's first beat is the primera over its bass (I6/4 → V7).
    """
    out = []
    for s, e, root, suspended in _prep_chords(a, z, fifths, beat, second, sus, cad64):
        if suspended == "64":   # the primera over the segunda's bass
            tones = (root, (root + _third()) % 12, (root + 7) % 12)
            bass = (root + 7) % 12
        else:
            tones = _dominant_sus(root) if suspended else _dominant(root)
            bass = root
        for x in _voicing(tones):
            out.append(_note(s, e - s, x, 0.48, "rh"))
        for k, x in enumerate(_bass_octave(43 + (bass - 43) % 12)):
            out.append(_note(s, e - s, x, 0.58 if k == 0 else 0.48, "lh"))
    return out


def _prep_chords(a: float, z: float, fifths: int, beat: float, second: bool, sus: bool = False,
                 cad64: bool = False) -> list[tuple]:
    """The chords of the way in (`_prep_notes`): [(start, end, root, suspended)]; `suspended` is "64"
    for the I6/4 (root = the tonic) that takes the place of the V7sus4 with `cad64`."""
    tonic = _home(fifths)
    five = (tonic + 7) % 12
    beats = max(1, round((z - a) / beat))
    chords = []
    if second and beats >= 2:
        cut = z - 2 * beat if sus and beats >= 3 else a + (beats // 2) * beat
        chords.append((a, cut, (tonic + 2) % 12, False))
        a = cut
    left = max(1, round((z - a) / beat))
    if cad64 and left >= 2 and not (second and beats == 2):   # I6/4 → V7, as choral arrangers write it
        chords += [(a, z - beat, tonic, "64"), (z - beat, z, five, False)]
    elif sus and left >= 2 and not (second and beats == 2):   # two beats only: II7 → V7 comes first
        chords += [(a, z - beat, five, True), (z - beat, z, five, False)]
    else:
        chords.append((a, z, five, False))
    return chords


def _tagged(notes: list[dict], segs: list[dict]) -> list[dict]:
    """Every note keeps the chord it was made from (`ch`: its pitch classes): the other instruments
    play that chord, also where the piano only plays two lines of it (an introduction)."""
    starts = [s["start"] for s in segs]
    import bisect
    for n in notes:
        i = bisect.bisect_right(starts, n["start"] + _EPS) - 1
        if 0 <= i < len(segs) and n["start"] < segs[i]["end"] - _EPS:
            n["ch"] = sorted(chord_tones(segs[i]))
    return notes


def _clear(piano: list[dict], a: float, z: float) -> list[dict]:
    """The piano notes without anything sounding in [a, z) (notes held into it are cut short)."""
    out = []
    for n in piano:
        if a - _EPS <= n["start"] < z - _EPS:
            continue
        if n["start"] < a - _EPS and n["start"] + n["dur"] > a + _EPS:
            n = dict(n, dur=round(a - n["start"], 6))
        out.append(n)
    return out


def _sung(data: dict) -> list[tuple[float, float]]:
    """When the choir sings: (start, end) of every sung note."""
    return sorted((n["start"], n["start"] + n["dur"]) for v in data["voices"] if v["id"] in VOICES
                  for n in v["notes"])


def _silences(sung: list[tuple[float, float]], a: float, z: float) -> list[tuple[float, float]]:
    """The stretches of [a, z) where no voice sings."""
    out, t = [], a
    for s, e in sung:
        if e <= t + _EPS:
            continue
        if s >= z - _EPS:
            break
        if s > t + _EPS:
            out.append((t, min(s, z)))
        t = max(t, e)
    if t < z - _EPS:
        out.append((t, z))
    return out


def _key_at(measures: list[dict], t: float, default: int) -> int:
    k = 0
    while k + 1 < len(measures) and measures[k + 1]["start"] <= t + _EPS:
        k += 1
    return measures[k].get("key", default) if measures else default


def _prepare_entry(piano: list[dict], measures: list[dict], sung, entry: float, earliest: float,
                   default_key: int, second: bool, sus: bool = False, cad64: bool = False) -> list[dict]:
    """The last beats before the choir comes in at `entry` (never before `earliest`): the way in."""
    k = 0
    while k + 1 < len(measures) and measures[k + 1]["start"] <= entry + _EPS:
        k += 1
    beat = beat_q(measures[k]["time"])
    a = max(earliest, entry - (1 + second + (sus or cad64)) * beat)
    if entry - a < beat / 2 - _EPS:
        return piano
    return _clear(piano, a, entry) + _prep_notes(a, entry, _key_at(measures, entry, default_key), beat, second, sus,
                                                 cad64)


def _real_key_change(measures: list[dict], k: int, sung_notes) -> bool:
    """A key signature read from an image can be wrong in one measure or two: a change counts when the
    new key lasts at least 4 measures and the notes sung there fit it better than the old key."""
    new, old = measures[k].get("key"), measures[k - 1].get("key")
    j = k
    while j < len(measures) and measures[j].get("key") == new:
        j += 1
    if j - k < 4:
        return False
    a, z = measures[k]["start"], measures[j - 1]["start"] + measures[j - 1]["length"]
    pcs = [p for s, p in sung_notes if a - _EPS <= s < z - _EPS]
    if not pcs:
        return False
    fits = {f: sum(1 for p in pcs if (p - tonic_pc(f)) % 12 in _MAJOR) for f in (new, old)}
    return fits[new] > fits[old]


def _prepare_key_changes(piano: list[dict], measures: list[dict], sung, default_key: int,
                         second: bool, notes=(), sus: bool = False, cad64: bool = False) -> tuple[list[dict], int]:
    """Where the key signature changes and the choir rests just before singing in the new key, the
    piano leads into it (the new key's II7 → V7). Where the voices sing straight on, the composer
    already wrote the way in: nothing is added. Returns the piano and how many were prepared."""
    done = 0
    for k in range(1, len(measures)):
        m, prev = measures[k], measures[k - 1]
        if m.get("key") == prev.get("key") or m["silent"] or prev["silent"] or m.get("intro"):
            continue
        if not _real_key_change(measures, k, notes):
            continue
        a, z = prev["start"], m["start"] + m["length"]
        gaps = [g for g in _silences(sung, a, z) if g[1] >= m["start"] - _EPS and g[1] < z - _EPS]
        if not gaps:
            continue
        g0, g1 = gaps[0]
        beat = beat_q(m["time"])
        if g1 - g0 < beat - _EPS:
            continue
        piano = _clear(piano, g0, g1) + _prep_notes(g0, g1, m.get("key", default_key), beat, second, sus, cad64)
        m["prepared"] = True
        done += 1
    return piano, done


def _for_piano(data: dict) -> dict:
    """A melody sung low (a men's quartet: the tenors' «soprano» around B3–E4) is played an octave
    higher, with the voice under it, as a pianist would: otherwise the right hand sinks into the
    left one and the chords turn muddy."""
    sop = sorted(n["midi"] for v in data["voices"] if v["id"] == "soprano" for n in v["notes"])
    if not sop or sop[len(sop) // 2] >= 62:
        return data
    out = dict(data)
    out["voices"] = [v if v["id"] not in ("soprano", "alto") else
                     {**v, "notes": [{**n, "midi": n["midi"] + 12} for n in v["notes"]]} for v in data["voices"]]
    return out


def _choir_spans(data: dict) -> list[tuple[float, float]]:
    return sorted((n["start"], n["start"] + n["dur"]) for v in data["voices"] if v["id"] in VOICES
                  for n in v["notes"])


def _key_breaks(data: dict) -> list[int]:
    """Where the key changes at a phrase break (the whole choir silent for a beat or more just
    before): a new stanza in a hymn written straight on («Salvador mis pasos guía»: la♭ | mi♭ | la♭).
    The stanza starts in the measure of the first note after that silence (its pickup)."""
    ms, spans, out = data["measures"], _choir_spans(data), []
    attacks = sorted(s for s, _e in spans)
    for k in range(1, len(ms)):
        if ms[k].get("key") == ms[k - 1].get("key") or ms[k]["silent"]:
            continue
        a, z = ms[k - 1]["start"], ms[k]["start"] + ms[k]["length"]
        beat = beat_q(ms[k]["time"])
        gaps = [g for g in _silences(spans, a, z) if g[1] - g[0] >= beat - _EPS and g[1] < z - _EPS]
        if not gaps:
            continue
        nxt = next((s for s in attacks if s >= gaps[-1][1] - _EPS), None)
        if nxt is not None:
            out.append(_index_at(ms, nxt))
    return out


def _melody_returns(data: dict) -> list[int]:
    """Where the first stanza's melody comes back (same rhythm, same steps, maybe in another key)
    for most of a stanza: the stanzas of a hymn written one after the other."""
    ms = data["measures"]
    sop = next((v["notes"] for v in data["voices"] if v["id"] == "soprano"), [])

    def bar(i):
        m = ms[i]
        return [(round(n["start"] - m["start"], 3), round(min(n["dur"], m["start"] + m["length"] - n["start"]), 3),
                 n["midi"]) for n in sop if m["start"] - _EPS <= n["start"] < m["start"] + m["length"] - _EPS]

    bars = [bar(i) for i in range(len(ms))]
    out = []
    for k in range(4, len(ms) - 3):
        w = min(k, len(ms) - k)
        if not bars[k] or not bars[0]:
            continue
        shift = bars[k][0][2] - bars[0][0][2]
        same = sum(1 for i in range(w) if [(o, d, p + shift) for o, d, p in bars[i]] == bars[k + i])
        if bars[0] == [(o, d, p - shift) for o, d, p in bars[k]] and same >= max(4, 0.8 * w):
            out.append(k)
    return out


def stanza_starts(data: dict) -> list[int]:
    """Index of the measure where each stanza starts: after each silent measure (as Coralis writes
    them); in a hymn written straight on (one made by hand), where the key changes at a phrase break
    or where the first stanza's melody comes back."""
    ms = data["measures"]
    base = [0] + [k for k in range(1, len(ms)) if ms[k - 1]["silent"] and not ms[k]["silent"]]
    if len(base) > 1 or len(ms) < 8:
        return base
    out = [0]
    for k in sorted(set(_key_breaks(data)) | set(_melody_returns(data))):
        if k - out[-1] >= 4 and len(ms) - k >= 4:
            out.append(k)
    return out


def _break_stanzas(data: dict, starts: list[int]) -> dict:
    """A silent measure (like the previous one) before every stanza that starts without one, and
    everything after it moved later: the room for the interlude."""
    ms = data["measures"]
    at = sorted(k for k in starts if 0 < k < len(ms) and not ms[k - 1]["silent"])
    if not at:
        return data
    new, moves, shift = [], [], 0.0
    for k, m in enumerate(ms):
        if k in at:
            prev = ms[k - 1]
            new.append(dict(prev, start=round(m["start"] + shift, 6), silent=True, added=True))
            moves.append((m["start"], prev["length"]))
            shift += prev["length"]
        new.append(dict(m, start=round(m["start"] + shift, 6)))

    def moved(t: float) -> float:
        return round(t + sum(add for a, add in moves if t >= a - _EPS), 6)

    for v in data["voices"]:
        for n in v["notes"]:
            n["start"] = moved(n["start"])
        for w in v.get("words", []):
            w["start"] = moved(w["start"])
    data["measures"] = new
    data["stanzas"] = [0] + [k for k in range(1, len(new)) if new[k - 1]["silent"] and not new[k]["silent"]]
    return data


def _widen_gaps(data: dict, gap: int, per: dict | None = None) -> dict:
    """Each silent measure between stanzas becomes `gap` measures (the same bar repeated), everything
    after it moved later: room for a longer interlude. `per` {n: measures}: the one after stanza n."""
    ms = data["measures"]
    ends = _stanza_ends(ms)
    order = [k + 1 for k in ends[:-1] if k + 1 < len(ms) and ms[k + 1]["silent"]]
    counts = {k: max(1, min(8, int((per or {}).get(i + 1, gap)))) for i, k in enumerate(order)}
    gaps = {k for k in order if counts[k] > 1}
    if not gaps:
        return data
    data = copy.deepcopy(data)
    new, shift, moves = [], 0.0, []
    for k, m in enumerate(data["measures"]):
        m2 = dict(m, start=round(m["start"] + shift, 6))
        new.append(m2)
        if k in gaps:
            for i in range(1, counts[k]):
                new.append(dict(m2, start=round(m2["start"] + i * m["length"], 6)))
            moves.append((m["start"] + m["length"], m["length"] * (counts[k] - 1)))
            shift += m["length"] * (counts[k] - 1)

    def moved(t: float) -> float:
        return round(t + sum(add for at, add in moves if t >= at - _EPS), 6)

    for v in data["voices"]:
        for n in v["notes"]:
            n["start"] = moved(n["start"])
        for w in v.get("words", []):
            w["start"] = moved(w["start"])
    data["measures"] = new
    data["stanzas"] = [0] + [k for k in range(1, len(new)) if new[k - 1]["silent"] and not new[k]["silent"]]
    return data


def _echo(piano: list[dict], ms: list[dict], first: int, last: int, to: float) -> list[dict]:
    """The piano notes of measures first…last again, starting at `to` (a phrase repeated as interlude)."""
    a, z = ms[first]["start"], ms[last]["start"] + ms[last]["length"]
    out = []
    for n in piano:
        if a - _EPS <= n["start"] < z - _EPS:
            out.append(dict(n, start=round(n["start"] - a + to, 6), dur=round(min(n["dur"], z - n["start"]), 6)))
    return out


# ---------------------------------------------------------------- the user's own touches
TEXTURES = {"": "Como el resto", "arpegio": "Arpegiado", "sostenido": "Acordes largos",
            "alternando": "Alternando (bajo y acorde por turnos)",
            "marcado": "Bajo marcado (bajo grave y corcheas que suben)",
            "pianista": "Como un pianista (bajo tranquilo)",
            "moderno": "Alabanza moderna (más movido)",
            "pulso": "Un acorde en cada tiempo", "silencio": "Sin piano",
            "nada": "Sin ningún instrumento"}
CHARACTERS = {"": "Normal", "tension": "Más tensión", "calma": "Más tranquilo"}
# how loud: a factor on every note of the accompaniment (mf = as the track is made)
LEVELS = {"pp": 0.55, "p": 0.7, "mp": 0.85, "mf": 1.0, "f": 1.18, "ff": 1.35}
_LEVEL_ORDER = ["pp", "p", "mp", "mf", "f", "ff"]
LEVEL_NAMES = {"pp": "pp (pianísimo, muy suave)", "p": "p (piano, suave)", "mp": "mp (mezzopiano, algo suave)",
               "mf": "mf (mezzoforte, normal)", "f": "f (forte, fuerte)", "ff": "ff (fortísimo, muy fuerte)"}
SECTION_DYNAMICS = {"": "Igual que el resto", **LEVEL_NAMES, "cresc": "Crece (crescendo)", "dim": "Baja (diminuendo)"}
DYN_PLANS = {"": "Igual en toda la pista (como antes)",
             "auto": "Natural: entra suave, crece de estrofa en estrofa, la última fuerte",
             "suave": "Oración: todo suave (pp – p – mp)",
             "marcha": "Marcha o alabanza: fuerte desde la entrada, la última muy fuerte"}
_SHAPE = {**dict(_SHAPES), **_COLOR_SHAPES}


def _between(between) -> dict[int, dict]:
    out = {}
    for n, c in (between or {}).items():
        try:
            n = int(n)
            out[n] = {"measures": max(0, min(8, int(c.get("measures") or 0))),
                      "chords": max(0, min(8, int(c.get("chords") or 0)))}
        except (TypeError, ValueError, AttributeError):
            continue
    return out


def _sections(sections) -> list[dict]:
    out = []
    for s in sections or ():
        try:
            a, b = int(s["from"]), int(s["to"])
        except (TypeError, ValueError, KeyError):
            continue
        sec = {"from": min(a, b), "to": max(a, b),
               "texture": s.get("texture") if s.get("texture") in TEXTURES else "",
               "character": s.get("character") if s.get("character") in CHARACTERS else "",
               "variant": int(s.get("variant") or 0) if int(s.get("variant") or 0) in (1, 2, 3) else 0,
               "dynamic": s.get("dynamic") if s.get("dynamic") in SECTION_DYNAMICS else ""}
        if s.get("part") in PARTS:   # a stretch of what the track adds: «from»/«to» count its measures from 1
            sec["part"] = s["part"]
        out.append(sec)
    return out


# the parts the track adds around the hymn, which the user may also change by stretches
PARTS = {"intro": "Introducción", "final": "Final"}


def _part_of(m: dict) -> str | None:
    """"" for a measure of the hymn, "intro" / "final" for one the track adds, None otherwise."""
    if m.get("coda") or m.get("number") == "final":
        return "final"
    if m.get("intro") or m.get("number") in ("intro", "inicio"):
        return "intro"
    return "" if isinstance(m.get("number"), int) else None


def _section_measures(ms: list[dict], sec: dict) -> list[dict]:
    """The measures of a stretch: by the hymn's numbers, or counted from 1 inside the introduction or
    the final the track adds."""
    part = sec.get("part") or ""
    if part:
        own = [m for m in ms if _part_of(m) == part]
        return own[max(0, sec["from"] - 1):sec["to"]]
    return [m for m in ms if isinstance(m.get("number"), int) and sec["from"] <= m["number"] <= sec["to"]]


def _segs_from_notes(notes: list[dict], measures: list[dict], default_key: int) -> list[dict]:
    """The chords the track plays (as `harmony` gives them) read back from its own notes: what a stretch
    of the introduction or the final is made of, to play it another way."""
    out, prev = [], None
    for t in _chord_timeline(notes, measures):
        pcs, bass = set(t["pcs"]), t["bass"]
        chord = name_chord(pcs, bass) or _infer(pcs, _key_at(measures, t["start"], default_key), prev)
        if chord is None:
            continue
        prev = chord
        out.append({"start": t["start"], "end": t["end"], "root": chord[0], "quality": chord[1],
                    "shape": _SHAPE.get(chord[1], chord[2]), "bass": 43 + (bass - 43) % 12, "written": True})
    return out


def _apply_part_sections(out: dict, sections: list[dict], style: str, variant: int) -> list[tuple[float, float]]:
    """The stretches the user changed inside the introduction or the final (music the track made):
    played again from their own chords, another way; the tune the piano plays there stays. Returns the
    spans where no instrument plays («Sin ningún instrumento»), cut after `_instruments`."""
    piano = out["voices"][-1]["notes"]
    ms, key0, hush = out["measures"], out.get("key", 0), []
    for sec in sections:
        if not sec.get("part"):
            continue
        span = _section_measures(ms, sec)
        if not span:
            continue
        a, z = span[0]["start"], span[-1]["start"] + span[-1]["length"]
        bar_end, ring = z, 0.0
        if span[-1] is ms[-1]:
            z = float("inf")   # the last chord may ring past the last measure: the new one rings as long
            ring = max((n["start"] + n["dur"] - bar_end for n in piano if n["start"] >= a - _EPS), default=0.0)
        if sec["texture"] in ("silencio", "nada"):
            piano = _clear(piano, a, z)
            if sec["texture"] == "nada":
                hush.append((a, z))
            continue
        if not (sec["texture"] or sec["character"] or sec["variant"]):
            continue   # only its loudness (`_dynamics`)
        here_notes = [n for n in piano if a - _EPS <= n["start"] < z - _EPS]
        segs = _segs_from_notes(here_notes, span, key0)
        if not segs:
            continue
        ch = sec["character"]
        if ch == "tension":
            segs = _tense(segs, out)
        elif ch == "calma":
            segs = _calm(segs)
        tex = sec["texture"] or style
        v = sec["variant"] or variant
        if tex == "pulso":
            tex, v = "sostenido", 3
        elif tex == "himno":
            tex = "sostenido"
        elif ch == "calma" and tex == "sostenido" and v == 2:
            v = 1
        tune = [{"start": n["start"], "dur": n["dur"], "midi": n["midi"]} for n in here_notes if n.get("mel")]
        src = dict(out, measures=ms, wide=out["accomp"].get("wide", False),
                   voices=[{"id": "soprano", "notes": tune, "words": []}])
        made = _tagged(_STYLE_FN[tex](src, segs, bool(tune), v), segs)
        scale = {"tension": 1.12, "calma": 0.75}.get(ch, 1.0)
        new = [dict(n, dur=round(min(n["dur"], z - n["start"]), 6), vel=round(min(1.0, n["vel"] * scale), 3))
               for n in made if a - _EPS <= n["start"] < z - _EPS]
        if ring > _EPS:
            for n in new:
                if abs(n["start"] + n["dur"] - bar_end) < _EPS:
                    n["dur"] = round(n["dur"] + ring, 6)
        piano = _clear(piano, a, z) + new
    out["voices"][-1]["notes"] = piano
    return hush


def _seg(start, end, root, quality, bass=None) -> dict:
    return {"start": start, "end": end, "root": root % 12, "quality": quality, "shape": _SHAPE[quality],
            "bass": bass, "written": True}


def _sung_pcs(voices: dict, a: float, z: float) -> set[int]:
    return {n["midi"] % 12 for ns in voices.values() for n in ns
            if n["start"] < z - _EPS and n["start"] + n["dur"] > a + _EPS}


def _fits(voices: dict, a: float, z: float, root: int, quality: str) -> bool:
    """No sung note rubs against the chord: every note the choir sings in [a, z) is a chord tone or at
    least a whole tone from all of them (a C sung over an A7, against its C♯, is a clash)."""
    tones = {(root + i) % 12 for i in _SHAPE[quality]}
    for p in _sung_pcs(voices, a, z):
        if p not in tones and any((p - c) % 12 in (1, 11) for c in tones):
            return False
    return True


def _tense(segs: list[dict], data: dict) -> list[dict]:
    """More tension, with the means of tonal harmony, only where the choir's notes allow it:
    the dominant gets its seventh (V → V7); before a cadence the dominant is first suspended (sus4 → V);
    a chord that lasts goes to the next one through that one's own dominant (secondary dominant) or,
    from I up to ii, through the diminished chord in between (I → ♯I°7 → ii)."""
    if _MINOR.get():   # (their degrees are the major key's: a minor hymn keeps its own harmony)
        return [dict(s) for s in segs]
    voices = {v["id"]: v["notes"] for v in data["voices"] if v["id"] in VOICES}
    out = []
    for i, s in enumerate(segs):
        s = dict(s)
        nxt = segs[i + 1] if i + 1 < len(segs) and abs(segs[i + 1]["start"] - s["end"]) < _EPS else None
        beat = beat_q(_measure_at(data["measures"], s["start"])["time"])
        length = s["end"] - s["start"]
        to_next = (nxt["root"] - s["root"]) % 12 if nxt else None
        if to_next == 5 and s["quality"] == "M" and _fits(voices, s["start"], s["end"], s["root"], "7"):
            s.update(quality="7", shape=_SHAPE["7"])
        if not nxt or length < 2 * beat - _EPS:
            out.append(s)
            continue
        cut = s["end"] - beat
        half = s["start"] + max(1, int(round(length / beat)) // 2) * beat
        if to_next == 5 and s["quality"] in ("M", "7") and _fits(voices, s["start"], half, s["root"], "sus4"):
            out += [dict(s, end=half, quality="sus4", shape=_SHAPE["sus4"]), dict(s, start=half)]
        elif (to_next == 2 and s["quality"] == "M" and nxt["quality"] == "m"
              and _fits(voices, cut, s["end"], s["root"] + 1, "dim7")):
            out += [dict(s, end=cut), _seg(cut, s["end"], s["root"] + 1, "dim7")]
        elif (nxt["quality"] in ("M", "m") and to_next not in (0, 5)
              and _fits(voices, cut, s["end"], nxt["root"] + 7, "7")):
            out += [dict(s, end=cut), _seg(cut, s["end"], nxt["root"] + 7, "7")]
        else:
            out.append(s)
    return out


def _passing(segs: list[dict], data: dict, more: bool = False) -> list[dict]:
    """Passing chords, as a hymn pianist adds them, only where the choir's notes allow it (`_fits`):
    - the dominant first suspended before it resolves to I (sus4 → V, a «4-3» at the cadence);
    - from I up to ii, the diminished chord in between (I → ♯I°7 → ii);
    - before IV, V, vi or ii, on the last beat of a chord that lasts, that chord's own dominant
      (I7 → IV, II7 → V, III7 → vi, VI7 → ii);
    - under a long held I (3 beats or more), the «tercera» over the same bass and back (I – IV/I – I).
    Never the substitutions of jazz: only what the hymn's own key gives.
    `more` (Callipari's suspensions and the augmented dominant, `_more_passing`) before all of these."""
    voices = {v["id"]: v["notes"] for v in data["voices"] if v["id"] in VOICES}
    out = []
    for i, s in enumerate(segs):
        s = dict(s)
        nxt = segs[i + 1] if i + 1 < len(segs) and abs(segs[i + 1]["start"] - s["end"]) < _EPS else None
        m = _measure_at(data["measures"], s["start"])
        beat, tonic = beat_q(m["time"]), tonic_pc(m.get("key", 0))
        beats = int(round((s["end"] - s["start"]) / beat))
        deg = (s["root"] - tonic) % 12
        if beats < 2:
            out.append(s)
            continue
        cut = s["end"] - beat
        to_next = (nxt["root"] - s["root"]) % 12 if nxt else None
        nxt_deg = (nxt["root"] - tonic) % 12 if nxt else None
        half = s["start"] + (beats // 2) * beat
        extra = _more_passing(s, nxt, deg, nxt_deg, beats, half, cut, voices) if more else None
        if extra:
            out += extra
        elif (nxt and deg == 7 and nxt_deg == 0 and s["quality"] in ("M", "7")
                and _fits(voices, s["start"], half, s["root"], "sus4")):
            out += [dict(s, end=half, quality="sus4", shape=_SHAPE["sus4"]), dict(s, start=half)]
        elif (nxt and deg == 0 and nxt_deg == 2 and s["quality"] == "M" and nxt["quality"] == "m"
              and _fits(voices, cut, s["end"], s["root"] + 1, "dim7")):
            out += [dict(s, end=cut), dict(_seg(cut, s["end"], s["root"] + 1, "dim7"), passing=True)]
        elif (nxt and nxt_deg == 9 and nxt["quality"] in ("m", "m7")
              and _fits(voices, cut, s["end"], nxt["root"] - 1, "dim7")):
            out += [dict(s, end=cut), dict(_seg(cut, s["end"], nxt["root"] - 1, "dim7"), passing=True)]
        elif (nxt and nxt_deg in (5, 7, 9, 2) and nxt["quality"] in ("M", "m", "7", "m7", "maj7") and to_next != 5
              and _fits(voices, cut, s["end"], nxt["root"] + 7, "7")):
            # I → V: the dominant's own dominant over the tonic still in the bass (II4/2, the seventh in the
            # bass), which then falls a half step to the dominant's third (V6), as «Hosanna!» writes it again and
            # again (B♭ – C/B♭ – F/A): the bass does not leap while the choir's bass holds the tonic
            keep = deg == 0 and nxt_deg == 7 and _bass_for(s) % 12 == tonic
            out += [dict(s, end=cut), dict(_seg(cut, s["end"], nxt["root"] + 7, "7", _bass_for(s) if keep else None),
                                           passing=True)]
        elif (nxt and deg == 0 and nxt_deg == 5 and s["quality"] == "M"
              and _fits(voices, cut, s["end"], s["root"], "7")):
            out += [dict(s, end=cut), dict(s, start=cut, quality="7", shape=_SHAPE["7"], passing=True)]
        elif (deg == 0 and s["quality"] == "M" and beats >= 3
              and _fits(voices, s["start"] + beat, s["end"] - beat, s["root"] + 5, "M")):
            bass = _bass_for(s)
            out += [dict(s, end=s["start"] + beat),
                    dict(_seg(s["start"] + beat, s["end"] - beat, s["root"] + 5, "M", bass), passing=True),
                    dict(s, start=s["end"] - beat)]
        else:
            out.append(s)
    return out


def _cadential64(segs: list[dict], data: dict) -> tuple[list[dict], int]:
    """The cadence of choral arrangers: before the dominant resolves home, the tonic chord over the
    dominant's bass (I6/4 → V7 → I, «Do/Sol – Sol7 – Do»). Only at a real cadence (the I that follows lasts
    two beats or more), on a dominant of two beats or more, and only where the choir's notes allow it
    (`_fits`: a leading tone sung against the I6/4 would rub). Returns the chords and how many it added."""
    if _MINOR.get():
        return [dict(s) for s in segs], 0
    voices = {v["id"]: v["notes"] for v in data["voices"] if v["id"] in VOICES}
    out, added = [], 0
    for i, s in enumerate(segs):
        nxt = segs[i + 1] if i + 1 < len(segs) and abs(segs[i + 1]["start"] - s["end"]) < _EPS else None
        m = _measure_at(data["measures"], s["start"])
        beat, tonic = beat_q(m["time"]), tonic_pc(m.get("key", 0))
        beats = int(round((s["end"] - s["start"]) / beat))
        if (nxt and beats >= 2 and (s["root"] - tonic) % 12 == 7 and s["quality"] in ("M", "7")
                and (nxt["root"] - tonic) % 12 == 0 and nxt["quality"] == "M"
                and nxt["end"] - nxt["start"] >= 2 * beat - _EPS and not s.get("passing")):
            half = s["start"] + (beats // 2) * beat
            if (_fits(voices, s["start"], half, tonic, "M")
                    and _fits(voices, half, s["end"], s["root"], "7")):
                bass = _bass_for(s)
                out += [dict(_seg(s["start"], half, tonic, "M", bass), passing=True, six4=True),
                        dict(s, start=half, quality="7", shape=_SHAPE["7"])]
                added += 1
                continue
        out.append(dict(s))
    return out, added


def _more_passing(s: dict, nxt: dict | None, deg: int, nxt_deg: int | None, beats: int, half: float, cut: float,
                  voices: dict) -> list[dict] | None:
    """More passing chords (Callipari's ideas, the «more» level), only where the choir's notes allow it:
    - the dominant going home through its augmented chord on the last beat (V → V+ → I: the fifth rises
      by half a step into the tonic's third), after its sus4 when there are three beats or more; only
      into a cadence (the I lasts two beats or more), not at every V → I;
    - a secondary dominant first suspended (A7sus4 → A7 → Dm: the note they share stays);
    - a minor chord coming in through its sus2 (Asus2 → Am)."""
    beat = s["end"] - cut
    if (nxt and deg == 7 and nxt_deg == 0 and s["quality"] in ("M", "7") and nxt["end"] - nxt["start"] >= 2 * beat - _EPS
            and _fits(voices, cut, s["end"], s["root"], "aug")):   # (only into a cadence: the I it reaches lasts)
        out = []
        if beats >= 3 and _fits(voices, s["start"], half, s["root"], "sus4") and half < cut - _EPS:
            out.append(dict(s, end=half, quality="sus4", shape=_SHAPE["sus4"], passing=True))
            out.append(dict(s, start=half, end=cut))
        else:
            out.append(dict(s, end=cut))
        out.append(dict(s, start=cut, quality="aug", shape=_SHAPE["aug"], passing=True))
        return out
    if (nxt and s["quality"] == "7" and deg != 7 and (nxt["root"] - s["root"]) % 12 == 5
            and _fits(voices, s["start"], half, s["root"], "7sus4")):
        return [dict(s, end=half, quality="7sus4", shape=_SHAPE["7sus4"], passing=True), dict(s, start=half)]
    if s["quality"] == "m" and _fits(voices, s["start"], half, s["root"], "sus2"):
        return [dict(s, end=half, quality="sus2", shape=_SHAPE["sus2"], passing=True), dict(s, start=half)]
    return None


def _walk(segs: list[dict], data: dict) -> list[dict]:
    """The bass line of a pianist playing alone: from chord to chord by step where it can, with the
    chord inverted when its third or fifth is nearer (C – C/B – Am…, F/A – Fm/A♭ – C/G), always on the
    root where a passage starts or ends (after a rest, at a stanza's end). Chosen for the whole line at
    once (the least leaping, the fewest inversions, never the melody's note doubled in the bass)."""
    if not segs:
        return segs
    sop = next((v["notes"] for v in data["voices"] if v["id"] == "soprano"), [])
    n = len(segs)
    joined = [i > 0 and abs(segs[i - 1]["end"] - segs[i]["start"]) < _EPS for i in range(n)]
    anchor = [not joined[i] or i == n - 1 or not joined[i + 1] if i + 1 < n else True for i in range(n)]
    ends_at = {round(m["start"] + m["length"], 6) for k, m in enumerate(data["measures"])
               if k + 1 < len(data["measures"]) and data["measures"][k + 1]["silent"]}
    for i, s in enumerate(segs):
        if round(s["end"], 6) in ends_at:
            anchor[i] = True

    def options(i):
        s = segs[i]
        steps = ([((s["pedal"] - s["root"]) % 12, 0.0)] if s.get("pedal") is not None else
                 [(s["shape"][2], 0.0)] if s.get("six4") else [(0, 0.0)] if anchor[i] or s.get("fixed")
                 else [(0, 0.0), (s["shape"][1], 1.0), (s["shape"][2], 2.5)])
        mel = _melody_at(sop, s["start"])
        out = []
        for off, pen in steps:
            pc = (s["root"] + off) % 12
            for x in range(38, 58):
                if x % 12 == pc:
                    extra = 1.5 if off and mel is not None and mel % 12 == pc else 0.0
                    out.append((x, pen + extra + abs(x - 48) / 12))
        return out

    def move(a, b):
        d = abs(a - b)
        return 1.0 if d == 0 else 0.0 if d <= 2 else 1.0 if d <= 4 else 2.0 if d == 5 else 2.5 if d == 7 else 3 + d / 6

    best = [{x: (c, None) for x, c in options(0)}]
    for i in range(1, n):
        row = {}
        for x, c in options(i):
            if joined[i]:
                prev, cost = min(((p, pc + move(p, x)) for p, (pc, _) in best[-1].items()), key=lambda r: r[1])
            else:
                prev, cost = min(((p, pc) for p, (pc, _) in best[-1].items()), key=lambda r: r[1])
            row[x] = (cost + c, prev)
        best.append(row)
    x = min(best[-1], key=lambda k: best[-1][k][0])
    line = [x]
    for i in range(n - 1, 0, -1):
        x = best[i][x][1]
        line.append(x)
    line.reverse()
    return [dict(s, bass=b) for s, b in zip(segs, line)]


def _fills(piano: list[dict], data: dict, segs: list[dict], ends: list[int], calm: bool = False) -> list[dict]:
    """Where the choir holds a note or rests for two beats or more inside a stanza (the end of a
    phrase), the right hand fills the wait with a short run in eighths, by step through the key, that
    leads to the note the choir comes back on: from below when the melody goes up, from above when it
    goes down. It starts on a note of the chord that sounds, and it is soft. `calm`: in quarters, two or
    three notes (as «Hosanna!» answers a slow phrase: a few quiet steps, not a run)."""
    step = 1.0 if calm else 0.5
    measures = data["measures"]
    voices = {v["id"]: v["notes"] for v in data["voices"] if v["id"] in VOICES}
    sop = voices.get("soprano", [])
    words = next((v.get("words") or [] for v in data["voices"] if v["id"] == "soprano"), [])
    every = sorted({round(n["start"], 6) for ns in voices.values() for n in ns})
    # the phrase is the melody's: where it holds, even if the other voices move
    attacks = sorted({round(n["start"], 6) for n in sop}) or every
    firsts = set()
    for k in range(len(measures)):   # a stanza's first sung note is an entry, not the end of a phrase
        if k == 0 or measures[k - 1]["silent"]:
            nxt = next((a for a in every if a >= measures[k]["start"] - _EPS), None)
            if nxt is not None:
                firsts.add(nxt)
    out = []
    for t0, u in zip(attacks, attacks[1:]):
        if u in firsts:
            continue
        ku = _index_at(measures, u)
        beat = beat_q(measures[ku]["time"])
        if u - t0 < 2 * beat - _EPS:
            continue
        # only at a phrase's real end, as the pianists of 30 arrangements do (they move on 13 % of the long
        # notes, Coralis did on 55 %): two beats only where the melody rests; three or more where it rests or
        # its syllable ends with a comma, a full stop… (a long note inside a phrase is left alone)
        word = next((w for w in reversed(words) if w["start"] <= t0 + _EPS), None)
        rests = not any(n["start"] < u - _EPS and n["start"] + n["dur"] > u - beat / 2 for n in sop)
        stop = bool(word and re.search(r"[,.;:!?»)]$", word.get("text", "")))
        if not (rests or (stop and u - t0 >= 3 * beat - _EPS)):
            continue
        if any(measures[j]["silent"] for j in range(_index_at(measures, t0), ku + 1)):
            continue
        target = next((n["midi"] for n in sop if abs(n["start"] - u) < _EPS), None)
        held = _melody_at(sop, u - 0.25) or _melody_at(sop, t0)
        if target is None:
            continue
        while target < 67:
            target += 12
        if held is not None:
            while held < target - 6:
                held += 12
        up = held is None or held <= target
        tonic = tonic_pc(measures[ku].get("key", data.get("key", 0)))
        scale = [x for x in range(target - 14, target + 15) if (x - tonic) % 12 in _MAJOR]
        ti = min(range(len(scale)), key=lambda i: abs(scale[i] - target))
        room = (2 if u - t0 >= 3 * beat - _EPS else 1) * beat
        count = min(3 if calm else 4, int(round(room / step)))
        for c in range(count, 1, -1):   # the first note of the run must belong to the chord
            start = u - c * step
            seg = next((s for s in segs if s["start"] - _EPS <= start < s["end"] - _EPS), None)
            idx = [ti - c + i for i in range(c)] if up else [ti + c - i for i in range(c)]
            if seg is None or min(idx) < 0 or max(idx) >= len(scale):
                continue
            run = [scale[i] for i in idx]
            # nothing new sung under the run (it would rub against a moving voice)
            if run[0] % 12 in chord_tones(seg) and not any(start + _EPS < a < u - _EPS for a in every):
                out += [_note(start + i * step, step, x, round((0.3 if calm else 0.34) + 0.03 * i, 3), "rh")
                        for i, x in enumerate(run)]
                break
    return out


def _index_at(measures: list[dict], t: float) -> int:
    k = 0
    while k + 1 < len(measures) and measures[k + 1]["start"] <= t + _EPS:
        k += 1
    return k


MOVE = 1.08   # «Más movimiento»: the last stanza a little faster (8 %)
BROAD = 0.92   # «Más ancho»: the last stanza broader, a little slower (as the songbooks' «broadly» after a modulation)


def _pace(move) -> str:
    """The last stanza's pace from the option: "rapido" (also True, as older tracks saved it), "ancho", or ""."""
    if move is True or move == "rapido":
        return "rapido"
    return "ancho" if move == "ancho" else ""


def _rit(data: dict, move=False) -> list[list[float]]:
    """Where the track slows down, as [from, to, speed at from, speed at to] in quarter notes (1 = the
    tempo chosen): the last measure of the introduction, back to the tempo when the choir comes in
    («a tempo»), the same at the end of every interlude; and the two measures before the last chord, which then keeps that slower pace."""
    ms = data["measures"]
    if not ms:
        return []
    out = []
    n_intro = data.get("accomp", {}).get("intro_measures", 0)
    sung = _sung(data)
    if n_intro and n_intro < len(ms) and sung:
        a, z = ms[n_intro - 1]["start"], sung[0][0]
        if z > a + _EPS:
            out.append([round(a, 6), round(z, 6), 1.0, 0.82])
    # the end of every interlude too: its last measure slows down, «a tempo» when the choir comes in again
    for k in (data.get("stanzas") or [])[1:]:
        if not 0 < k < len(ms) or not ms[k - 1].get("silent"):
            continue
        a = ms[k - 1]["start"]
        z = next((s for s, _e in sung if s >= a - _EPS), None)
        if z is not None and z > a + _EPS and z - a <= ms[k - 1]["length"] + ms[k]["length"] + _EPS:
            out.append([round(a, 6), round(z, 6), 1.0, 0.85])
    coda = [k for k, m in enumerate(ms) if m.get("coda")]
    last = coda[-1] if coda else len(ms) - 1
    first = max(n_intro, last - 2)
    a, z = ms[first]["start"], ms[last]["start"]
    end = ms[-1]["start"] + ms[-1]["length"]
    slow = 0.86 if data.get("accomp", {}).get("ending") == "fuerte" else 0.72   # (a strong ending broadens a little)
    f0 = 1.0
    stanzas = data.get("stanzas") or []
    pace = {"rapido": MOVE, "ancho": BROAD}.get(_pace(move))
    if pace and len(stanzas) >= 2 and 0 < stanzas[-1] < len(ms):
        # «Más movimiento» / «Más ancho»: from where the choir comes in for the last stanza up to the final rit.
        k = stanzas[-1]
        b = next((s for s, _e in sung if s >= ms[k - 1]["start"] - _EPS), ms[k]["start"])
        b = max([b] + [zz for _a, zz, *_ in out if zz <= a + _EPS])
        if a > b + _EPS:
            out.append([round(b, 6), round(a, 6), pace, pace])
            f0 = pace
    if z > a + _EPS:
        out.append([round(a, 6), round(z, 6), f0, slow])
        out.append([round(z, 6), round(end + 64, 6), slow, slow])
    final = out[-2:] if z > a + _EPS else []
    keep = []   # stretches never overlap (an «interlude» right after the introduction, «Exaltado sea tu nombre»)
    for s in sorted(out, key=lambda s: (s[0], s[1])):
        if keep and s[0] < keep[-1][1] - _EPS:
            if not any(s is f for f in final):
                continue                          # a later stretch that overlaps: left out
            keep[-1][1] = s[0]                    # the final rit. always stays: the one before stops there
            if keep[-1][1] <= keep[-1][0] + _EPS:
                keep.pop()
        keep.append(s)
    return keep


def _speed(rit, q: float) -> float:
    for a, z, f0, f1 in rit:
        if a - _EPS <= q < z:
            return f0 + (f1 - f0) * (q - a) / (z - a)
    return 1.0


def _grow(piano: list[dict], data: dict, ends: list[int]) -> list[dict]:
    """The accompaniment grows from stanza to stanza, as in a pianist's arrangement: the first stanza
    soft and light (no low octaves), the last one fuller (the chords struck again on every beat, the
    bass in octaves, a little louder); the ones between as they are."""
    measures = data["measures"]
    starts = data.get("stanzas") or [0]
    if len(starts) < 2 or len(ends) < 2:
        return piano
    span = lambda i: (measures[starts[i]]["start"], measures[ends[i]]["start"] + measures[ends[i]]["length"])
    a1, z1 = span(0)
    aL, zL = span(min(len(starts), len(ends)) - 1)
    out = []
    lows = {(n["start"], n["midi"]) for n in piano if n.get("hand") == "lh"}
    for n in piano:
        if a1 - _EPS <= n["start"] < z1 - _EPS:
            if n.get("hand") == "lh" and (n["start"], n["midi"] + 12) in lows:
                continue   # the low octave under the bass: not yet
            out.append(dict(n, vel=round(n["vel"] * 0.8, 3)))
        elif aL - _EPS <= n["start"] < zL - _EPS:
            n = dict(n, vel=round(min(1.0, n["vel"] * 1.12), 3))
            beat = beat_q(_measure_at(measures, n["start"])["time"])
            if n.get("hand") == "rh" and n["dur"] >= 2 * beat - _EPS and n["vel"] < 0.8:
                t, first = n["start"], True   # a held chord (not the melody) struck again on each beat
                while t < n["start"] + n["dur"] - _EPS:
                    d = min(beat, n["start"] + n["dur"] - t)
                    out.append(dict(n, start=round(t, 6), dur=round(d, 6), vel=n["vel"] if first else round(n["vel"] * 0.8, 3)))
                    t += beat
                    first = False
                continue
            out.append(n)
            if (n.get("hand") == "lh" and n["midi"] - 12 >= 31 and n["dur"] >= beat - _EPS
                    and not any(m.get("hand") == "lh" and m["midi"] < n["midi"]
                                and m["start"] - _EPS <= n["start"] < m["start"] + m["dur"] - _EPS for m in piano)):
                out.append(dict(n, midi=n["midi"] - 12, vel=round(n["vel"] * 0.85, 3)))   # bass in octaves
        else:
            out.append(n)
    return out


def _colors(segs: list[dict], data: dict) -> list[dict]:
    """Sober colors, as arrangers of hymns use them, only where the choir's notes leave room: the
    «tercera» (IV) with its major seventh, vi and ii with their seventh (ii7 is the classic way to V).
    The tonic and the dominant stay as they are."""
    voices = {v["id"]: v["notes"] for v in data["voices"] if v["id"] in VOICES}
    out = []
    for s in segs:
        m = _measure_at(data["measures"], s["start"])
        degree = (s["root"] - tonic_pc(m.get("key", data.get("key", 0)))) % 12
        new = {(5, "M"): "maj7", (9, "m"): "m7", (2, "m"): "m7"}.get((degree, s["quality"]))
        if _MINOR.get() and degree == 9:   # (in a minor hymn that is its tonic: it stays as it is)
            new = None
        if (new and s["end"] - s["start"] >= beat_q(m["time"]) - _EPS
                and _fits(voices, s["start"], s["end"], s["root"], new)):
            s = dict(s, quality=new, shape=_SHAPE[new])
        out.append(s)
    return out


def _calm(segs: list[dict]) -> list[dict]:
    """Calmer: plain triads (no sevenths) and a chord that comes back right away is simply held."""
    plain = {"7": "M", "maj7": "M", "m7": "m", "dim7": "dim", "m7b5": "dim"}
    out = []
    for s in segs:
        q = plain.get(s["quality"], s["quality"])
        s = dict(s, quality=q, shape=_SHAPE[q])
        last = out[-1] if out else None
        if last and abs(last["end"] - s["start"]) < _EPS and (last["root"], last["quality"]) == (s["root"], q):
            last["end"] = s["end"]
        else:
            out.append(s)
    return out


def _apply_sections(piano: list[dict], sections: list[dict], data: dict, segs: list[dict], style: str,
                    melody: bool, variant: int, mute: list) -> list[dict]:
    """Each stretch the user changed, played again its own way over its own measures."""
    measures = data["measures"]
    shaped = {"": segs}
    for sec in sections:
        if sec.get("part"):
            continue   # the introduction or the final: once the track has made them (`_apply_part_sections`)
        if sec["texture"] in ("silencio", "nada"):
            mute.append([sec["from"], sec["to"]])
            if sec["texture"] == "nada":   # every instrument silent there (cut after `_instruments`)
                data.setdefault("hush", []).append([sec["from"], sec["to"]])
            continue
        if not (sec["texture"] or sec["character"] or sec["variant"]):
            continue   # only its loudness changes (`_dynamics`, at the end)
        span = [m for m in measures if isinstance(m.get("number"), int) and sec["from"] <= m["number"] <= sec["to"]
                and not m["silent"]]
        if not span:
            continue
        a, z = min(m["start"] for m in span), max(m["start"] + m["length"] for m in span)
        ch = sec["character"]
        if ch not in shaped:
            shaped[ch] = _tense(segs, data) if ch == "tension" else _calm(segs)
        here = [dict(s, start=max(s["start"], a), end=min(s["end"], z)) for s in shaped[ch]
                if s["end"] > a + _EPS and s["start"] < z - _EPS]
        tex = sec["texture"] or style
        v = sec["variant"] or variant
        if tex == "pulso":
            tex, v = "sostenido", 3
        elif ch == "calma" and tex == "sostenido" and v == 2:
            v = 1   # calm: the bass does not walk
        notes = _tagged(_STYLE_FN[tex](_for_piano(data), here, melody, v), here)
        scale = {"tension": 1.12, "calma": 0.75}.get(ch, 1.0)
        new = []
        for n in notes:
            if a - _EPS <= n["start"] < z - _EPS:
                n = dict(n, dur=round(min(n["dur"], z - n["start"]), 6), vel=round(min(1.0, n["vel"] * scale), 3))
                new.append(n)
        piano = _clear(piano, a, z) + new
    return piano


# the chords of an interlude, by how many the user asked for: tonic → subdominant → dominant, and the
# «preparación de segunda» (II7) before the «segunda» (V7) right before the choir comes in
_PROGRESSIONS = {
    1: ["V7"], 2: ["I", "V7"], 3: ["I", "IV", "V7"], 4: ["I", "IV", "II7", "V7"],
    5: ["I", "vi", "IV", "II7", "V7"], 6: ["I", "I7", "IV", "iv", "II7", "V7"],
    7: ["I", "iii", "vi", "IV", "I", "II7", "V7"], 8: ["I", "I7", "IV", "iv", "I", "vi", "II7", "V7"],
}
_DEGREES = {"I": (0, "M"), "I7": (0, "7"), "ii": (2, "m"), "II7": (2, "7"), "iii": (4, "m"), "IV": (5, "M"),
            "iv": (5, "m"), "V7": (7, "7"), "vi": (9, "m")}
# the same names in a minor key: i, i7 (→ iv), iiø, V/V, ♭III, iv (the plagal goes iv → iv), V7, ♭VI
_DEGREES_MINOR = {"I": (0, "m"), "I7": (0, "m7"), "ii": (2, "dim"), "II7": (2, "7"), "iii": (3, "M"), "IV": (5, "m"),
                  "iv": (5, "m"), "V7": (7, "7"), "vi": (8, "M")}


def _deg(name: str) -> tuple[int, str]:
    """(offset from the tonic, quality) of a degree's name, in the hymn's mode."""
    return (_DEGREES_MINOR if _MINOR.get() else _DEGREES)[name]


def _modulate(data: dict, semitones: int) -> int | None:
    """The last stanza (and what follows) `semitones` higher: the voices and the key signatures. Returns
    the index of its first measure (None with a single stanza)."""
    from .model.transpose import key_after

    starts = data.get("stanzas") or []
    if len(starts) < 2:
        return None
    k0 = starts[-1]
    a = data["measures"][k0]["start"]
    for m in data["measures"][k0:]:
        m["key"] = key_after(m.get("key", data.get("key", 0)), semitones)
    for v in data["voices"]:
        for n in v["notes"]:
            if n["start"] >= a - _EPS:
                n["midi"] += semitones
    return k0


def _modulation(a: float, z: float, measures: list[dict], old_key: int, new_key: int, second: bool,
                sus: bool, climb: bool = False, direct: bool = False, sway: bool = False) -> list[dict]:
    """The way from the old key to the new one, before the last stanza: the old «primera» held, then the
    new key's way in (II7 → V7sus4 → V7, a beat each; fewer if there is no room). With the walking bass
    it goes down by step (D – C – B♭ into E♭, as in the arrangements)."""
    beat = beat_q(_measure_at(measures, z - _EPS)["time"])
    beats = max(1, int(round((z - a) / beat)))
    t_new, t_old, q_old = _home(new_key), _home(old_key), _tq()
    if sway and beats >= 4:   # «vaivén», as «The Day of Resurrection» in «Hosanna!» goes up a tone: over the old
        # key's dominant in the bass, its fourth and its second take turns (IV/V – ii/V, a beat each), then the
        # same over the NEW key's dominant, the last beat its V7: the bass only moves once, by the modulation
        out, t = [], a
        first = beats // 2
        ii = "dim" if _MINOR.get() else "m"
        for i in range(beats):
            end = z if i == beats - 1 else t + beat
            home = t_old if i < first else t_new
            five = (home + 7) % 12
            if i == beats - 1:
                out.append(dict(_seg(t, end, five, "7"), fixed=True))
            else:
                root, q = ((home + 5) % 12, _tq()) if i % 2 == 0 else ((home + 2) % 12, ii)
                out.append(dict(_seg(t, end, root, q, 43 + (five - 43) % 12), fixed=True, pedal=five))
            t = end
        return out
    if direct:   # «directo»: the old key's chord one beat, then at once the new key's V7 (as the choral
        # arrangements do it right after the cadence: D → B♭7 → E♭), no pivot, no suspension
        out = []
        t = a + beat if beats >= 2 else a
        if t > a:
            out.append(dict(_seg(a, t, t_old, q_old), fixed=True))
        out.append(dict(_seg(t, z, t_new + 7, "7"), fixed=True))
        return out
    if climb:   # «sube»: the old dominant suspended, then the bass climbs by half steps into the new one,
        # each suspended (in the songbook, a half step up: E7sus → F7sus → F7 → B♭), always on its root
        d_old, d_new = (t_old + 7) % 12, (t_new + 7) % 12
        chain = [(d_old + i, "7sus4") for i in range((d_new - d_old) % 12)]
        chain += [(d_new, "7sus4"), (d_new, "7")] if sus else [(d_new, "7")]
        chain = chain[-max(1, beats):]
        out, t = [], a
        if beats > len(chain):
            t = z - len(chain) * beat
            out.append(dict(_seg(a, t, t_old, q_old), fixed=True))
        for i, (root, q) in enumerate(chain):
            end = z if i == len(chain) - 1 else t + beat
            out.append(dict(_seg(t, end, root, q), fixed=True))
            t = end
        return out
    tail = (["II7"] if second else []) + (["V7sus4"] if sus else []) + ["V7"]
    while len(tail) > max(1, beats - 1):
        tail.pop(0)
    out, t = [], a
    if beats > len(tail):
        t = z - len(tail) * beat
        out.append(_seg(a, t, t_old, q_old))
    degrees = {"II7": (2, "7"), "V7sus4": (7, "7sus4"), "V7": (7, "7")}
    for i, name in enumerate(tail):
        off, q = degrees[name]
        end = z if i == len(tail) - 1 else t + beat
        out.append(_seg(t, end, t_new + off, q))
        t = end
    return out


def _progression(count: int, a: float, z: float, measures: list[dict], default_key: int,
                 second: bool, sus: bool = False, cad64: bool = False) -> list[dict]:
    """`count` chords filling [a, z) in the key the choir comes in: whole beats each, the longer ones
    first (the harmony moves faster toward the entry). Without `second`, ii instead of II7."""
    m = _measure_at(measures, z - _EPS)
    beat = beat_q(m["time"])
    tonic = _home(_key_at(measures, z - _EPS, default_key))
    beats = max(1, int(round((z - a) / beat)))
    names = _PROGRESSIONS[max(1, min(beats, count, 8))]
    if not second:
        names = ["ii" if x == "II7" else x for x in names]
    base, extra = divmod(beats, len(names))
    out, t = [], a
    for i, name in enumerate(names):
        d = (base + (1 if i < extra else 0)) * beat
        end = z if i == len(names) - 1 else t + d
        off, q = _deg(name)
        if cad64 and name == "V7" and i == len(names) - 1 and end - t >= 2 * beat - _EPS:
            mid = t + int(round((end - t) / beat)) // 2 * beat
            dom = 43 + (tonic + 7 - 43) % 12
            out += [dict(_seg(t, mid, tonic, _tq(), dom), six4=True), _seg(mid, end, tonic + off, q)]
        elif sus and name == "V7" and i == len(names) - 1 and end - t >= 2 * beat - _EPS:
            out += [_seg(t, end - beat, tonic + off, "7sus4"), _seg(end - beat, end, tonic + off, q)]
        else:
            out.append(_seg(t, end, tonic + off, q))
        t = end
    return out


# the chords of a final chosen by number (after the choir's last chord; always ending on the «primera»)
_FINALS = {
    1: ["I"], 2: ["IV", "I"], 3: ["IV", "iv", "I"], 4: ["vi", "IV", "V7", "I"], 5: ["I7", "IV", "iv", "V7", "I"],
    6: ["vi", "ii", "IV", "iv", "V7", "I"], 7: ["I7", "IV", "iv", "I", "vi", "V7", "I"],
    8: ["I7", "IV", "iv", "I", "vi", "II7", "V7", "I"],
}


def _choice(c) -> dict:
    """{measures, chords} as the window sends them (0 = automatic), checked."""
    c = c if isinstance(c, dict) else {}
    out = {}
    for k in ("measures", "chords"):
        try:
            v = int(c.get(k) or 0)
        except (TypeError, ValueError):
            v = 0
        out[k] = max(0, min(8, v))
    out["dyn"] = c.get("dyn") if c.get("dyn") in LEVELS else ""
    return out


def _per_measure(m: dict) -> int:
    """How many chords a measure takes in an introduction or a final chosen by number: two in a long
    measure (4/4, 6/8, 12/8), one in a short one."""
    return 2 if m["length"] >= 3 + _EPS else 1


def _chord_intro(data: dict, choice: dict, style: str, variant: int, second: bool, sus: bool, walk: bool,
                 default_key: int) -> dict:
    """An introduction of chords, as the user chose it: `measures` measures (0: as many as the chords need)
    of `chords` chords (0: as many as fit) from _PROGRESSIONS, played in the track's style, ending on V7
    right where the choir comes in (a pickup included). Instead of the introduction."""
    ms = data["measures"]
    sung = _sung(data)
    if not ms or not sung:
        return data
    k0 = (data.get("stanzas") or [0])[0]
    full_len = ms[k0]["time"][0] * 4 / ms[k0]["time"][1]
    m_full = next((m for m in ms[k0:] if m["length"] >= full_len - _EPS), ms[k0])
    L = full_len
    per = _per_measure(m_full)
    count = choice.get("chords") or 0
    bars = choice.get("measures") or 0
    if not bars:
        bars = max(1, -(-(count or 4) // per))
    if not count:
        count = min(8, max(2, bars * per))
    total = bars * L
    _shift_all(data, total)
    data["measures"] = [dict(m_full, start=round(k * L, 6), length=round(L, 6), number="intro", intro=True, muted=False,
                             silent=False, interlude=False, coda=False) for k in range(bars)] + ms
    data["stanzas"] = [k + bars for k in data.get("stanzas", [])]
    data["accomp"]["intro_measures"] = bars
    first = sung[0][0] + total
    segs = _progression(count, 0.0, first, data["measures"], default_key, second, sus)
    if walk:
        segs = _walk(segs, data)
    fn = _STYLE_FN["sostenido" if style == "himno" else style]
    made = [n for n in _tagged(fn(_for_piano(data), segs, False, variant), segs) if n["start"] < first - _EPS]
    data["voices"][-1]["notes"] = _clear(data["voices"][-1]["notes"], 0.0, first) + made
    data["accomp"]["entry_chords"] = len({(round(g["start"], 6)) for g in segs})
    return data


def _chord_ending(choice: dict, data: dict, measures: list[dict], last: int, default_key: int, style: str,
                  variant: int, walk: bool, colors: bool, cad64: bool = False) -> tuple[list[dict], list[dict]]:
    """A final as the user chose it: after the choir's last chord, `measures` measures (0: as many as the
    chords need) of `chords` chords (0: as many as fit) from _FINALS, the last one (the «primera») in
    the last measure, rolled and left to ring. Returns the notes and the measures, as _ending does."""
    m = measures[last]
    key = m.get("key", default_key)
    tonic = _home(key)
    beat = beat_q(m["time"])
    L = m["length"]
    t0 = m["start"] + L
    per = _per_measure(m)
    count = choice.get("chords") or 0
    bars = choice.get("measures") or 0
    if not bars:
        bars = 1 if (count or 2) <= 1 else 1 + -(-((count or 2) - 1) // per)
    if not count:
        count = min(8, (bars - 1) * per + 1) if bars > 1 else 2
    coda = [dict(m, start=round(t0 + i * L, 6), number="final", silent=True, coda=True, muted=False,
                 interlude=False, intro=False) for i in range(bars)]
    measures[last + 1:] = coda   # (the style reads the measures the chords fall in)
    names = _FINALS[max(1, min(8, count))]
    if bars == 1 and len(names) > 1:   # all in one measure: the «primera» on its second half
        half = max(beat, round(L / 2 / beat) * beat)
        last_at = t0 + (half if half < L - _EPS else L / 2)
    else:
        last_at = t0 + (bars - 1) * L
    room = int(round((last_at - t0) / beat))
    names = names[-(min(len(names) - 1, room) + 1):]   # (keep the end: the way into the «primera»)
    pre = names[:-1]
    segs, t = [], t0
    if pre:
        base, extra = divmod(room, len(pre))
        for i, name in enumerate(pre):   # whole beats, the longer chords first
            end = last_at if i == len(pre) - 1 else t + (base + (1 if i < extra else 0)) * beat
            off, q = _deg(name)
            if cad64 and name == "V7" and end - t >= 2 * beat - _EPS:   # I6/4 → V7
                mid = t + int(round((end - t) / beat)) // 2 * beat
                segs += [dict(_seg(t, mid, tonic, _tq(), 43 + (tonic + 7 - 43) % 12), six4=True), _seg(mid, end, tonic + off, q)]
            else:
                segs.append(_seg(t, end, tonic + off, q))
            t = end
    ring = 2 * L
    segs.append(_seg(last_at, last_at + ring, tonic, "M" if _last_third() == 4 else "m"))
    if walk:
        segs = _walk(segs, data)
    fn = _STYLE_FN["sostenido" if style == "himno" else style]
    notes = [n for n in _tagged(fn(_for_piano(data), segs[:-1], False, variant), segs[:-1])
             if t0 - _EPS <= n["start"] < last_at - _EPS] if pre else []
    prev = sorted(n["midi"] for n in notes if n.get("hand") == "rh" and n["start"] >= last_at - beat - _EPS) or None
    one = {tonic, (tonic + _last_third()) % 12, (tonic + 7) % 12}
    rh = _led(one, prev)
    final = [_note(last_at, ring, x, 0.58 if i == 0 else 0.5, "lh")
             for i, x in enumerate(sorted(_bass_octave(43 + (tonic - 43) % 12)))]
    final += [_note(last_at, ring, x, 0.5, "rh") for x in rh]
    if colors:   # the ninth on top, as the other finals
        top = max(rh)
        nine = top + ((tonic + 2 - top) % 12 or 12)
        if nine <= top + 7:
            final.append(_note(last_at, ring, nine, 0.36, "rh"))
    for i, n in enumerate(sorted(final, key=lambda n: n["midi"])):
        n["roll"] = i
        n["ch"] = sorted(one)
    return notes + final, coda


ENDINGS = {"amen": "Amén (cuarto grado, cuarto menor, primera)", "largo": "Acorde largo",
           "coro": "Con el coro (el piano sigue bajo su último acorde y termina un poco después)",
           "frase": "Repetir la última frase", "inicio": "Como en el principio (la introducción otra vez)",
           "alto": "Suave y en lo alto (el acorde sube y se apaga)",
           "prestado": "Con acordes prestados (♭VII → ♭VI → ♭VII → I)",
           "pedal": "Sobre pedal (I – IV/I – I – IV/I – IV – I, el bajo queda en el tono)",
           "fuerte": "Fuerte (IV – V y el acorde repetido con acentos)",
           "grande": "Amén grande (el bajo baja bajo la tónica, ♭VI – iv – iiø7, lleno)",
           "apaga": "Se apaga (I – v7 cada vez más suave, quinta grave al final)",
           "vaiven": "Se ensancha (V – I – V – I, la voz de arriba sube)",
           "subida": "Sube al acorde final (ii7 – V7 con corcheas que suben, la primera sostenida)",
           "dominante": "Sobre la dominante (el bajo en la quinta, V7sus – V – ii – IV – V7 – I)",
           "amen_largo": "Amén largo (el cuarto sostenido con una figura arriba, luego la primera)",
           "lejos": "Lejano (el bajo muy grave, los acordes muy agudos, se apaga)"}


MODES = {"auto": "Automático (lo dice el último acorde)", "mayor": "Mayor", "menor": "Menor"}


def accompany(data: dict, *args, mode: str = "auto", picardy: bool = False, **kw) -> dict:
    """The accompaniment (`_accompany`, where the options are told) in the hymn's mode: `mode` "auto" (a minor
    hymn is found by its last chord, `is_minor`), "mayor" or "menor". In a minor key the piano cadences on the
    major dominant (V7 → i), its fourth is minor, its introductions, preparations, interludes and finals are
    minor ones; `picardy`: the very last chord major (the «tercera de picardía»)."""
    found, written = minor_key(data)
    minor = mode == "menor" or (mode == "auto" and found)
    picardy = bool(minor and (picardy or written))   # (the hymn's own major ending: the piano ends with it)
    t1, t2 = _MINOR.set(minor), _PICARDY.set(picardy)
    try:
        out = _accompany(data, *args, **kw)
    finally:
        _MINOR.reset(t1)
        _PICARDY.reset(t2)
    out.setdefault("accomp", {}).update(minor=minor, picardy=picardy,
                                        mode=mode if mode in MODES else "auto")
    return out


def _accompany(data: dict, style: str = "arpegio", intro: bool = True, interludes: bool = True,
              gap: int = 1, prep: bool = True, key_prep: bool = True, melody: bool = False,
              variant: int = 1, ending: str = "amen", mute=(), acapella=(), opening: str = "suave",
              sections=(), between=None, starts=None, walk: bool = True, grow: bool = True, fills: bool = True,
              rit: bool = True, colors: bool = True, sus: bool = True, modulate: int = 0,
              lead: str = "piano", extras=(), passing: int = 0, descant: bool = False,
              stagger: bool = False, wide: bool = False, climb: bool = False, seconds: bool = False,
              where: dict | None = None, move=False, mod_way: str = "baja",
              intro_kind: str = "frase", entry=None, final=None, dyn: str = "", dyn_stanzas=None,
              relay: bool = False, figures: bool = False, parts: bool = False, cad64: bool = False,
              clean: bool = False, acapella_phrase: str = "") -> dict:
    """The player's data with one more voice, «piano»: the accompaniment track, with an introduction
    (the last phrase of the first stanza) in front of everything, and `gap` measures of interlude
    between stanzas (1: the last chord held; more: the stanza's last phrase before it). Before the choir
    comes in (after the introduction and every interlude) the piano gives the dominant, preceded by its
    own dominant if `prep` («preparación de segunda»); with `key_prep`, also before a change of key.
    `variant` 1-3 changes how the style plays; `ending` how it finishes (ENDINGS); `mute` [[from, to]]
    measure numbers and `acapella` stanza numbers (from 1) are left without piano; `opening` how it
    begins (OPENINGS). `sections` [{from, to, texture, character, variant}]: stretches (measure numbers)
    played another way (TEXTURES), with more tension or calmer (CHARACTERS); `between` {n: {measures,
    chords}}: the interlude after stanza n, its length and how many chords fill it (0: automatic).
    `walk`: where the piano plays alone, the bass walks by step with inverted chords (`_walk`);
    `grow`: the first stanza soft and light, the last one fuller (`_grow`); `fills`: a short run where
    the choir holds or rests at a phrase's end (`_fills`); `rit`: slower at the end of the introduction
    and before the last chord (`out["rit"]`, for the player and the files); `colors`: maj7 on IV, ii7, vi7
    where the choir allows, and a ninth on top of the last chord; `sus`: the dominant suspended (V7sus4 → V7)
    right before the choir comes in; `modulate` 1, 2 or 3: the last stanza half a tone, a tone or a minor third higher, the
    interlude before it leading there (`_modulate`, `_modulation`)."""
    style = style if style in _STYLE_FN else "arpegio"
    gap = max(1, min(8, int(gap or 1))) if interludes else 1
    between = _between(between) if interludes else {}
    if lead == "organ" and style in ("arpegio", "alternando", "marcado", "moderno"):   # an organ holds its chords; it does not break them
        style = "sostenido"
    data = copy.deepcopy(data)
    data["wide"] = bool(wide)   # the arpeggio's left hand broken wide (1-5-8-10); read by style_arpeggio
    # the stanzas: found (also in a hymn written straight on), or where the user said they start
    ms0 = data["measures"]
    found = stanza_starts(data)
    if starts is not None:
        nums = {int(x) for x in starts if str(x).lstrip("-").isdigit()}
        first = {}
        for k, m in enumerate(ms0):
            first.setdefault(m.get("number"), k)
        chosen_starts = sorted({0} | {first[x] for x in nums if x in first})
    else:
        chosen_starts = found
    start_numbers = [ms0[k].get("number") for k in chosen_starts]
    found_numbers = [ms0[k].get("number") for k in found]
    written = [k for k in range(1, len(ms0)) if ms0[k - 1]["silent"] and not ms0[k]["silent"]]
    if interludes:
        data = _break_stanzas(data, chosen_starts)
    data = _widen_gaps(data, gap, {n: c["measures"] for n, c in between.items() if c.get("measures")})
    modulate = max(0, min(3, int(modulate or 0)))
    mod_at = _modulate(data, modulate) if modulate else None
    if mod_at is None:
        modulate = 0
    measures = data["measures"]
    segs = harmony(data)
    passing = max(0, min(2, int(passing or 0)))
    if passing:
        segs = _passing(segs, data, passing >= 2)
    cadences = 0
    if cad64:   # I6/4 → V7 → I at the choir's cadences
        segs, cadences = _cadential64(segs, data)
    if colors:
        segs = _colors(segs, data)
    # while the choir sings, the piano accompanies (the melody only if asked); where the piano plays
    # alone (introduction, interludes) it plays the tune, so the choir knows the hymn and its pace
    variant = variant if variant in (1, 2, 3) else 1
    ending = ending if ending in ENDINGS else "amen"
    # what the piano plays alone (introduction, echoes, the last phrase again) is taken from `full`: there
    # the bass may walk by step with inverted chords; under the choir it follows the sung bass
    full = _tagged(_STYLE_FN[style](_for_piano(data), _walk(segs, data) if walk else segs, True, variant), segs)
    piano = _tagged(_STYLE_FN[style](_for_piano(data), segs, melody, variant), segs)
    ends = _stanza_ends(measures)
    for notes in (full, piano):
        _sustain_endings(notes, measures, ends)
    if fills:
        piano += [dict(n, fill=True) for n in _fills(piano, data, segs, ends, calm=fills == "negras")]
    figures = bool(figures) and lead != "organ" and style != "himno"
    if figures:   # the pianist's figure changes from stanza to stanza (it also grows: no `_grow` on top)
        piano = _figures(piano, data, segs, ends, melody)
    elif grow:
        piano = _grow(piano, data, ends)
    mute = [list(x) for x in mute or ()]
    sections = _sections(sections)
    piano = _apply_sections(piano, sections, data, segs, style, melody, variant, mute)
    _sustain_endings(piano, measures, ends)
    extra, entries, chosen = [], [], []
    if interludes:
        k = 1
        while k < len(measures) - 1:
            if not measures[k]["silent"]:
                k += 1
                continue
            run = k
            while run + 1 < len(measures) and measures[run + 1]["silent"]:
                run += 1
            before = [s for s in segs if s["end"] <= measures[k]["start"] + _EPS]
            stanza = ends.index(k - 1) + 1 if (k - 1) in ends else None
            count = between.get(stanza, {}).get("chords", 0) if stanza else 0
            if count:   # the user chose how many chords: a progression from the book rules, into the entry
                for x in range(k, run + 1):
                    measures[x]["interlude"] = True
                chosen.append((k, run, count))
                k = run + 1
                continue
            if (k - 1) in ends and run > k:   # a longer interlude: the stanza's last phrase, then the dominant
                for x in range(k, run + 1):
                    measures[x]["interlude"] = True
                n = run - k
                first = max(0, k - n)
                while measures[first]["silent"] or measures[first].get("intro"):
                    first += 1
                extra += _echo(full, measures, first, k - 1, measures[k]["start"])
                if before:
                    extra += _interlude(before[-1], measures[run])
            elif before:
                for x in range(k, run + 1):
                    if (k - 1) in ends:
                        measures[x]["interlude"] = True
                    extra += _interlude(before[-1], measures[x])
            if (k - 1) in ends:
                entries.append((measures[k]["start"], run))
            k = run + 1
    if mod_at is not None:   # the way into the last stanza, in its new key (whatever the interlude was)
        run = mod_at - 1
        k = run
        # chosen chords there: the whole interlude becomes the modulation; an echo of the last phrase
        # stays, and only the last silent measure changes key
        if any(c[1] == run for c in chosen):
            while k - 1 > 0 and measures[k - 1]["silent"]:
                k -= 1
        for x in range(k, run + 1):
            measures[x]["interlude"] = True
        chosen = [c for c in chosen if c[1] != run] + [(k, run, "mod")]
    piano += extra
    sung = _sung(data)
    key0 = data.get("key", 0)
    for earliest, run in entries:   # into the next stanza: from its first sung note back
        nxt = next((s for s, _e in sung if s >= measures[run]["start"] + measures[run]["length"] - _EPS), None)
        if nxt is not None:
            piano = _prepare_entry(piano, measures, sung, nxt, earliest, key0, prep, sus, cad64)
    for k, run, count in chosen:
        a = measures[k]["start"]
        nxt = next((s for s, _e in sung if s >= measures[run]["start"] + measures[run]["length"] - _EPS), None)
        if nxt is None:
            continue
        if count == "mod":
            psegs = _modulation(a, nxt, measures, measures[k - 1].get("key", key0), measures[mod_at].get("key", key0),
                                prep, sus, mod_way == "sube", mod_way == "directo", mod_way == "vaiven")
        else:
            psegs = _progression(count, a, nxt, measures, key0, prep, sus, cad64)
        if walk:
            psegs = _walk(psegs, data)
        fn = _STYLE_FN["sostenido" if style == "himno" else style]
        piano = _clear(piano, a, nxt) + [n for n in _tagged(fn(_for_piano(data), psegs, False, variant), psegs)
                                          if a - _EPS <= n["start"] < nxt - _EPS]
    prepared = 0
    if key_prep:
        notes = [(n["start"], n["midi"] % 12) for v in data["voices"] if v["id"] in VOICES for n in v["notes"]]
        piano, prepared = _prepare_key_changes(piano, measures, sung, key0, prep, notes, sus, cad64)
    piano = _silence_parts(piano, data, ends, sung, mute, acapella, acapella_phrase)
    final = _choice(final)
    entry = _choice(entry)
    if ends and (final["measures"] or final["chords"]):   # the final the user chose, by measures and chords
        coda_notes, coda = _chord_ending(final, data, measures, ends[-1], key0, style, variant, walk, colors, cad64)
        last = measures[ends[-1]]
        piano = _clear(piano, last["start"] + last["length"], float("inf")) + coda_notes
        measures[ends[-1] + 1:] = coda
    elif ends:   # the way it finishes, after the choir's last chord
        last = measures[ends[-1]]
        lo = max((a for a, _z in sung if a < last["start"] + last["length"] - _EPS), default=last["start"])
        coda_notes, coda = _ending(ending, full, segs, measures, ends[-1], key0, colors, ends[0], modulate,
                                   sung_last=lo)
        # «coro»: the piano plays from the choir's last chord on (it moves under it, then finishes)
        cut = lo if ending == "coro" else last["start"] + last["length"]
        piano = _clear(piano, cut, float("inf")) + coda_notes
        measures[ends[-1] + 1:] = coda   # (nothing is sung after the last stanza)

    out = copy.deepcopy(data)
    out.pop("wide", None)
    hush = out.pop("hush", [])
    out["voices"].append({"id": "piano", "name": "Piano (pista)", "notes": piano, "words": []})
    out["accomp"] = {"style": style, "intro_measures": 0, "segments": len(segs), "gap": gap, "melody": melody,
                     "key_changes_prepared": prepared, "variant": variant, "ending": ending,
                     "sections": sections, "walk": walk, "grow": grow, "fills": fills, "rit": rit, "colors": colors, "sus": sus, "modulate": modulate, "mod_way": mod_way if modulate else "baja", "passing": passing, "descant": descant, "stagger": stagger, "wide": wide, "between": {str(n): c for n, c in between.items()},
                     "starts": start_numbers if starts is not None else None, "stanza_starts": start_numbers,
                     "found_starts": found_numbers, "written_starts": [ms0[k].get("number") for k in written],
                     "figures": figures, "interludes": len([k for k in ends[:-1] if k + 1 < len(measures) and measures[k + 1]["silent"]])}
    span = data.pop("acapella_span", None)
    out["accomp"]["acapella_phrase"] = acapella_phrase if acapella_phrase in ACAPELLA_PHRASES else ""
    out["accomp"]["acapella_measures"] = ([_measure_at(measures, span[0]).get("number"),
                                           _measure_at(measures, span[1] - 0.01).get("number")] if span else None)
    intro_kind = intro_kind if intro_kind in INTROS else "frase"
    out["accomp"]["intro_kind"] = intro_kind
    out["accomp"]["entry"], out["accomp"]["final"] = entry, final
    if ends and (entry["measures"] or entry["chords"]):   # the introduction the user chose, in chords
        out = _chord_intro(out, entry, style, variant, prep, sus, walk, key0)
    elif intro and ends and intro_kind == "propia":
        out = _own_intro(out, variant, sus, key0)
    elif intro and ends:
        out = _with_intro(out, ends[0], full, intro_kind == "primera")
        if prep or intro_kind == "primera":   # the introduction ends on I: II7 → V7 just before the choir comes in
            sung = _sung(out)
            n_intro = out["accomp"]["intro_measures"]
            start = out["measures"][n_intro]["start"] if n_intro < len(out["measures"]) else None
            first = next((s for s, _e in sung), None)
            if start is not None and first is not None:
                last_intro = out["measures"][n_intro - 1]
                earliest = last_intro["start"] + min(beat_q(last_intro["time"]), last_intro["length"] / 2)
                if intro_kind == "primera":   # the way in with the track's own movement, not struck chords
                    k = _index_at(out["measures"], first)
                    beat = beat_q(out["measures"][k]["time"])
                    a = max(earliest, first - (1 + prep + (sus or cad64)) * beat)
                    if first - a >= beat / 2 - _EPS:
                        psegs = [dict(_seg(s0, e0, root, "M", 43 + (root + 7 - 43) % 12), six4=True) if susp == "64"
                                 else _seg(s0, e0, root, "7sus4" if susp else "7")
                                 for s0, e0, root, susp in _prep_chords(a, first, _key_at(out["measures"], first, key0),
                                                                        beat, prep, sus, cad64)]
                        fn = _STYLE_FN["sostenido" if style == "himno" else style]
                        made = [n for n in _tagged(fn(_for_piano(out), psegs, False, variant), psegs)
                                if a - _EPS <= n["start"] < first - _EPS]
                        out["voices"][-1]["notes"] = _clear(out["voices"][-1]["notes"], a, first) + made
                else:
                    out["voices"][-1]["notes"] = _prepare_entry(out["voices"][-1]["notes"], out["measures"], sung,
                                                                first, earliest, key0, prep, sus, cad64)
    climbed = _climb(out, sus) if climb else 0
    out["accomp"].update(climb=climb, climbed=climbed)
    opening = opening if opening in OPENINGS else "suave"
    strong = _plan_levels(dyn, 1, ending)[0] if not entry.get("dyn") else entry["dyn"]
    if opening == "suave" and strong in ("f", "ff"):   # a march comes in strong: no fading in (the chord still rolled)
        out = _opening(out, "directo", key0)
        first = sorted((n for n in out["voices"][-1]["notes"] if n["start"] < _EPS), key=lambda n: n["midi"])
        for i, n in enumerate(first):
            n.setdefault("roll", i)
        out["accomp"]["opening"] = opening
    else:
        out = _opening(out, opening, key0)
    out["accomp"]["gaps_filled"] = _no_gaps(out, interludes)
    part_hush = _apply_part_sections(out, sections, style, variant)
    ends_out = [k for k in range(len(out["measures"])) if not out["measures"][k]["silent"]
                and (k + 1 == len(out["measures"]) or out["measures"][k + 1]["silent"])]
    move = _pace(move)
    out["accomp"].update(move=move, seconds=seconds, seconds_added=_add_seconds(out, ends_out) if seconds else 0)
    out["rit"] = _rit(out, move) if rit or move else []
    if move and not rit:   # only the faster last stanza, no rit.
        out["rit"] = [r for r in out["rit"] if r[2] == r[3] and r[2] in (MOVE, BROAD)]
    out["voices"][-1]["notes"].sort(key=lambda n: (n["start"], n["midi"]))
    out["accomp"]["where"] = where or {}
    out["accomp"]["relay"] = bool(relay)
    out["accomp"]["parts"] = bool(parts)
    out["accomp"].update(cad64=bool(cad64), cadences=cadences)
    if clean:   # the piano out of the choir's way (no rubs, the tune on top)
        c, mv = _clean_under_choir(out)
        out["accomp"].update(cleaned=c, lowered=mv)
    out["accomp"]["clean"] = bool(clean)
    out = _instruments(out, lead, extras, descant, stagger, where, relay, parts)
    if hush or part_hush:   # «Sin ningún instrumento»: the choir alone in those measures (or silence)
        spans = [(m["start"], m["start"] + m["length"]) for m in out["measures"]
                 if isinstance(m.get("number"), int) and any(a <= m["number"] <= b for a, b in hush)]
        spans += [(a, z if z != float("inf") else 1e9) for a, z in part_hush]
        for v in out["voices"]:
            if v["id"] == "piano" or v.get("inst"):
                v["notes"] = _minus(_soft_edges(v["notes"], _joined(spans), out["measures"], hold=v["id"] == "piano"), spans)
    out = _dynamics(out, dyn, dyn_stanzas, entry.get("dyn", ""), final.get("dyn", ""), sections, ending)
    return out


# ---------------------------------------------------------------- the other instruments
LEADS = {"piano": "Piano", "organ": "Órgano"}
EXTRAS = {"strings": "Cuerdas", "flute": "Flauta", "organ": "Órgano suave (debajo del piano)",
          "harp": "Arpa", "oboe": "Oboe", "clarinet": "Clarinete", "bassoon": "Fagot",
          "horn": "Cornos", "trumpet": "Trompetas", "trombone": "Trombones", "tuba": "Tuba", "timpani": "Timbales"}
# how the window shows them, and what each one does when the program decides («auto»)
EXTRA_GROUPS = [("Cuerdas y teclados", ["strings", "harp", "organ"]), ("Maderas", ["flute", "oboe", "clarinet", "bassoon"]),
                ("Metales", ["horn", "trumpet", "trombone", "tuba"]), ("Percusión", ["timpani"])]
EXTRA_HINTS = {
    "strings": "Chelos, violas y violines sostienen los acordes, suaves; más llenos en la última estrofa",
    "flute": "La melodía donde el coro no canta (introducción, interludios y final) y respuestas en los finales de frase",
    "organ": "Un órgano suave sostiene los acordes debajo del piano",
    "harp": "Acordes desplegados donde el coro no canta (introducción, interludios, final)",
    "oboe": "La melodía de la introducción si no hay flauta; una segunda melodía en las estrofas de en medio",
    "clarinet": "La melodía de la introducción si no hay flauta ni oboe; si no, una voz de en medio sostenida desde la 2.ª estrofa",
    "bassoon": "El bajo, suave, desde la 2.ª estrofa",
    "horn": "Dos cornos sostienen el acorde desde la 2.ª estrofa: llenan sin tapar",
    "trumpet": "Dos trompetas en la última estrofa y el final, arriba del acorde",
    "trombone": "Dos trombones en la última estrofa y el final, en el registro medio",
    "tuba": "El bajo en la última estrofa y el final",
    "timpani": "Un golpe al entrar la última estrofa y un redoble que crece hasta el acorde final",
}


def _chord_timeline(notes: list[dict], measures: list[dict]) -> list[dict]:
    """The chord the piano plays on every beat (what it holds and what it breaks into arpeggios), as
    segments {start, end, pcs, bass}: what the other instruments play from. It follows everything the
    track does (introduction, interludes, modulation, a cappella stanzas, the ending)."""
    notes = [n for n in notes if not n.get("fill") and not n.get("mel")]   # (the melody has passing notes)
    segs = []
    for m in measures:
        beat = beat_q(m["time"])
        a = m["start"]
        while a < m["start"] + m["length"] - _EPS:
            b = min(a + beat, m["start"] + m["length"])
            w, low = {}, None
            for n in notes:
                s, e = n["start"], n["start"] + n["dur"]
                if e <= a + _EPS or s >= b - _EPS:
                    continue
                w[n["midi"] % 12] = w.get(n["midi"] % 12, 0) + min(e, b) - max(s, a) + (0.5 * beat if s <= a + _EPS else 0)
                if low is None or n["midi"] < low:
                    low = n["midi"]
            said = {}
            for n in notes:
                if n.get("ch") and n["start"] < b - _EPS and n["start"] + n["dur"] > a + _EPS:
                    k = tuple(n["ch"])
                    said[k] = said.get(k, 0) + min(n["start"] + n["dur"], b) - max(n["start"], a)
            if w and said:
                pcs = frozenset(max(said, key=said.get))
                bass = low % 12
                if segs and segs[-1]["pcs"] == pcs and segs[-1]["bass"] == bass and abs(segs[-1]["end"] - a) < _EPS:
                    segs[-1]["end"] = b
                else:
                    segs.append({"start": a, "end": b, "pcs": pcs, "bass": bass, "low": low})
            elif w:
                bass = low % 12
                total = sum(w.values())
                best, score = None, None
                for root in range(12):
                    for q, shape in _SHAPES:
                        tones = {(root + i) % 12 for i in shape}
                        if len(tones & set(w)) < 2:
                            continue
                        sc = (sum(w.get(x, 0) for x in tones) - 1.3 * sum(v for x, v in w.items() if x not in tones)
                              - 0.12 * total * len(tones - set(w)) - (0.08 * total if root != bass else 0)
                              - 0.01 * total * _SHAPES.index((q, shape)))
                        if score is None or sc > score:
                            best, score = (root, shape), sc
                if best:
                    pcs = frozenset((best[0] + i) % 12 for i in best[1])
                    if segs and segs[-1]["pcs"] == pcs and segs[-1]["bass"] == bass and abs(segs[-1]["end"] - a) < _EPS:
                        segs[-1]["end"] = b
                    else:
                        segs.append({"start": a, "end": b, "pcs": pcs, "bass": bass, "low": low})
            a = b
    return segs


def _held(parts: list[list[tuple[float, float, int]]], vel: float, hand: str, inst: str | None = None) -> list[dict]:
    """Chord notes (start, end, midi) joined where the same note goes on: a held, legato line."""
    out, open_ = [], {}
    for a, z, x in sorted((n for p in parts for n in p), key=lambda n: (n[0], n[2])):
        prev = open_.get(x)
        if prev is not None and abs(prev["start"] + prev["dur"] - a) < _EPS:
            prev["dur"] = round(z - prev["start"], 6)
            continue
        n = _note(a, z - a, x, vel, hand)
        if inst:
            n["inst"] = inst
        out.append(n)
        open_[x] = n
    return out


def _stanza_scale(out: dict):
    """The loudness of each stanza for the instruments that join in: softer in the first one, fuller in
    the last (as the piano grows)."""
    starts = [out["measures"][k]["start"] for k in out.get("stanzas", [])
              if k < len(out["measures"])]

    def scale(t: float) -> float:
        if len(starts) < 2:
            return 1.0
        i = sum(1 for s in starts if s <= t + _EPS) - 1
        return 0.85 if i <= 0 else 1.12 if i == len(starts) - 1 else 1.0
    return scale


def _three(pcs, bass: int) -> set[int]:
    """Three notes of a four-note chord for the upper strings: without the fifth over the bass (it
    adds the least), so the third and the seventh, which give the chord its color, stay."""
    pcs = set(pcs)
    if len(pcs) <= 3:
        return pcs
    root = name_chord(pcs, bass)
    fifth = (root[0] + 7) % 12 if root else None
    if fifth in pcs:
        pcs.discard(fifth)
    else:
        pcs.discard(min(pcs, key=lambda x: (x != bass, x)))
    return pcs


def _strings(segs: list[dict], scale, lo: int = 57, hi: int = 77, measures: list[dict] | None = None) -> list[dict]:
    """The string section: the cellos on the bass, violas and violins on the chord, voice-led and held
    (they never stop between two chords that share a note)."""
    low, high, prev, cello = [], [], None, None
    for s in segs:
        b = 40 + (s["bass"] - 40) % 12
        if cello is not None and abs(b + 12 - cello) < abs(b - cello) and b + 12 <= 55:
            b += 12
        cello = b
        chord = _led(_three(s["pcs"], s["bass"]), prev, lo, hi)
        prev = chord
        low.append((s["start"], s["end"], b))
        high += [(s["start"], s["end"], x) for x in chord]
    if measures:   # the cellos walk: a leap of a third to the next chord gets the note in between, on the
        # last beat of a chord that lasts (a line that sings, as the cello does in the arrangements)
        walked = []
        for i, (a, z, b) in enumerate(low):
            nxt = low[i + 1] if i + 1 < len(low) else None
            m = _measure_at(measures, a)
            beat = beat_q(m["time"])
            if nxt and abs(nxt[0] - z) < _EPS and z - a >= 2 * beat - _EPS and 3 <= abs(nxt[2] - b) <= 4:
                step = 1 if nxt[2] > b else -1
                mid = next((x for x in (b + 2 * step, b + step) if (x - tonic_pc(m.get("key", 0))) % 12 in _MAJOR
                            and 0 < abs(x - b) < abs(nxt[2] - b)), None)
                if mid is not None:
                    walked += [(a, z - beat, b), (z - beat, z, mid)]
                    continue
            walked.append((a, z, b))
        low = walked
    notes = _held([low], 0.38, "lh") + _held([high], 0.3, "rh")
    for n in notes:
        n["vel"] = round(n["vel"] * scale(n["start"]), 3)
    return notes


def _organ_pad(segs: list[dict], scale, lo: int = 53, hi: int = 72) -> list[dict]:
    """A soft organ under the piano: the chord held, voice-led, in the middle of the keyboard."""
    parts, prev = [], None
    for s in segs:
        chord = _led(set(s["pcs"]), prev, lo, hi)
        prev = chord
        parts += [(s["start"], s["end"], x) for x in chord]
    notes = _held([parts], 0.24, "rh")
    for n in notes:
        n["vel"] = round(n["vel"] * scale(n["start"]), 3)
    return notes


def _flute(piano: list[dict], sung: list[tuple[float, float]]) -> list[dict]:
    """The flute plays the melody where the piano plays it alone (introduction, the phrase repeated in
    the interludes, the ending): never over the choir."""
    def free(n):
        a, z = n["start"], n["start"] + n["dur"]
        return not any(s < z - 0.05 and e > a + 0.05 for s, e in sung)
    mel = [n for n in piano if n.get("mel") and free(n)]
    if not mel:
        return []
    mid = sorted(n["midi"] for n in mel)[len(mel) // 2]
    up = 12 if mid < 67 else 0
    return [dict(_note(n["start"], n["dur"], n["midi"] + up, 0.62, "rh"), inst="flute", tune=True) for n in mel]


def _descant(segs: list[dict], out: dict, lo: int, hi: int, everywhere: bool = False) -> list[dict]:
    """A second melody over the choir in the last stanza («contracanto»): one note a chord, held, a
    note of the chord above the soprano, moving by the smallest step (mostly against the melody's
    direction), never on the soprano's own note when another one fits."""
    starts = out.get("stanzas") or [0]
    ms = out["measures"]
    a = ms[starts[-1]]["start"] if starts[-1] < len(ms) and not everywhere else 0
    sop = next((v["notes"] for v in out["voices"] if v["id"] == "soprano"), [])
    sung = _sung(out)
    end = max((e for s, e in sung), default=0)
    piano = next((v["notes"] for v in out["voices"] if v["id"] == "piano"), [])
    if everywhere:   # from the first note to the last chord: where the choir is silent it sings over the piano
        end = max((n["start"] + n["dur"] for n in piano), default=end)
    notes, prev, prev_top = [], None, None
    middle = (lo + hi) / 2
    for s in segs:
        if s["end"] <= a + _EPS or s["start"] >= end - _EPS:
            continue
        top = _melody_at(sop, s["start"] + _EPS)
        if top is None and everywhere:
            over = [n["midi"] for n in piano if n.get("hand") == "rh" and n["start"] <= s["start"] + _EPS < n["start"] + n["dur"]]
            top = max(over) if over else lo - 3
        if top is None:
            continue
        floor = max(lo, top + 3)
        cands = [x for x in range(floor, hi + 1) if x % 12 in s["pcs"]]
        if not cands:
            continue
        def cost(x):
            c = abs(x - prev) if prev is not None else abs(x - (lo + hi) / 2) / 2
            c += 3 if x % 12 == top % 12 else 0
            c += 1.5 if x % 12 == s["bass"] else 0   # the third or the fifth sing better than the bass's note
            c += 0.25 * abs(x - middle)               # it stays in the middle: it must not outshine the choir
            if prev is not None and prev_top is not None and top != prev_top and x != prev:
                c += 1.5 if (x > prev) == (top > prev_top) else 0   # mostly against the melody's direction
            return c
        x = min(cands, key=cost)
        notes.append((max(s["start"], a), min(s["end"], end), x))
        prev, prev_top = x, top
    return _held([notes], 0.5, "rh")


def _from_second(notes: list[dict], out: dict) -> list[dict]:
    """Nothing in the first stanza (the introduction stays): they join for the second one, as the
    arrangements add the cello or the violins as the hymn goes on."""
    starts = out.get("stanzas") or []
    ms = out["measures"]
    if len(starts) < 2:
        return notes
    a = ms[starts[0]]["start"]
    k = starts[1] - 1
    while k > starts[0] and ms[k]["silent"]:
        k -= 1
    z = ms[k]["start"] + ms[k]["length"]   # the end of the first stanza: the interlude already has them
    return [n for n in notes if not (a - _EPS <= n["start"] < z - _EPS)]


def _stanza_spans(out: dict) -> list[tuple[float, float]]:
    """Where each stanza is sung: from its first measure to its last one with singing (not the interlude)."""
    ms, starts = out["measures"], [k for k in (out.get("stanzas") or [0]) if k < len(out["measures"])]
    spans = []
    for i, k in enumerate(starts):
        z = starts[i + 1] - 1 if i + 1 < len(starts) else len(ms) - 1
        while z > k and (ms[z]["silent"] or ms[z].get("coda")):
            z -= 1
        spans.append((ms[k]["start"], ms[z]["start"] + ms[z]["length"]))
    return spans


def _inside(notes: list[dict], spans: list[tuple[float, float]]) -> list[dict]:
    """Only what sounds inside these stretches (cut at their edges)."""
    edges, t = [], 0.0
    for a, z in sorted(spans):
        if a > t + _EPS:
            edges.append((t, a))
        t = max(t, z)
    edges.append((t, float("inf")))
    return _minus(notes, edges)


def _section(segs: list[dict], scale, lo: int, hi: int, k: int, vel: float, top: bool = True) -> list[dict]:
    """A section of `k` players holding the chord (the top — or lowest — k notes of a voice-led chord in lo..hi)."""
    parts, prev = [], None
    for sg in segs:
        chord = _led(_three(sg["pcs"], sg["bass"]), prev, lo, hi)
        prev = chord
        parts += [(sg["start"], sg["end"], x) for x in (sorted(chord)[-k:] if top else sorted(chord)[:k])]
    notes = _held([parts], vel, "rh")
    for n in notes:
        n["vel"] = round(n["vel"] * scale(n["start"]), 3)
        n["hand"] = "rh" if n["midi"] >= 60 else "lh"
    return notes


def _bass_part(segs: list[dict], scale, lo: int, vel: float) -> list[dict]:
    """The bass of every chord, held, in the octave from `lo`."""
    notes = _held([[(sg["start"], sg["end"], lo + (sg["bass"] - lo) % 12) for sg in segs]], vel, "lh")
    for n in notes:
        n["vel"] = round(n["vel"] * scale(n["start"]), 3)
    return notes


def _harp(segs: list[dict], scale, measures: list[dict]) -> list[dict]:
    """Every chord broken upwards in eighths from a low bass, each note left ringing until the chord changes."""
    notes = []
    for sg in segs:
        a, z = sg["start"], sg["end"]
        if z - a < 0.5 - _EPS:
            continue
        tones, x = [36 + (sg["bass"] - 36) % 12], None
        x = tones[0]
        while len(tones) < 8:
            x += 1
            if x > 81:
                break
            if x % 12 in sg["pcs"] and x - tones[-1] >= (5 if len(tones) == 1 else 3):
                tones.append(x)
        step = 0.5 if beat_q(_measure_at(measures, a)["time"]) <= 1.5 else 0.5
        for i, m in enumerate(tones[: max(1, int((z - a) / step + _EPS))]):
            on = a + i * step
            notes.append(_note(on, z - on, m, round(0.45 * scale(on), 3), "rh" if m >= 60 else "lh"))
    return notes


def _timpani(out: dict, segs: list[dict], everywhere: bool = False) -> list[dict]:
    """A stroke on the tonic where the last stanza comes in (with «all», where every stanza does), and a
    roll growing into the final chord."""
    ms = out["measures"]
    if not ms or not segs:
        return []
    tone = lambda pc: 41 + (pc - 41) % 12
    tonic = lambda q: _home(_measure_at(ms, q).get("key", 0))
    notes = []
    starts = [k for k in (out.get("stanzas") or [0]) if k < len(ms)]
    sung = _sung(out)
    for k in (starts if everywhere else starts[-1:]):
        q = next((sa for sa, _e in sung if sa >= ms[k]["start"] - _EPS), None)
        if q is None:
            continue
        m = _measure_at(ms, q)
        down = m["start"] if q - m["start"] < _EPS else m["start"] + m["length"]   # the first downbeat sung
        if down < ms[-1]["start"] + ms[-1]["length"]:
            notes.append(_note(down, 1.5, tone(tonic(down)), 0.55, "lh"))
    last = segs[-1]
    t = tone(tonic(last["start"]))
    beat = beat_q(_measure_at(ms, last["start"])["time"])
    roll = max(0.0, last["start"] - beat)
    q = roll
    while q < last["start"] - _EPS:   # the roll: quick strokes, louder and louder
        notes.append(_note(q, 0.25, t, round(0.25 + 0.3 * (q - roll) / beat, 3), "lh"))
        q += 0.125
    notes.append(_note(last["start"], max(2.0, last["end"] - last["start"]), t, 0.7, "lh"))
    return notes


WHERE = {"auto": "Donde el programa decida", "all": "En toda la pista", "bars": "En estos compases"}


def _bar_numbers(text) -> set[int]:
    """«1-10, 22-33, 55» → the measure numbers."""
    out = set()
    for part in str(text or "").replace(";", ",").split(","):
        part = part.strip().replace("–", "-")
        if not part:
            continue
        a, _, b = part.partition("-")
        try:
            x, y = int(a), int(b or a)
        except ValueError:
            continue
        out.update(range(min(x, y), max(x, y) + 1))
    return out


def _minus(notes: list[dict], spans: list[tuple[float, float]]) -> list[dict]:
    """The notes without the stretches in `spans` (cut around them; what is left shorter than an eighth goes)."""
    out = []
    for n in notes:
        pieces = [(n["start"], n["start"] + n["dur"])]
        for x, y in spans:
            nxt = []
            for a, z in pieces:
                if y <= a + _EPS or x >= z - _EPS:
                    nxt.append((a, z))
                    continue
                if x > a + _EPS:
                    nxt.append((a, x))
                if y < z - _EPS:
                    nxt.append((y, z))
            pieces = nxt
        out += [dict(n, start=round(a, 6), dur=round(z - a, 6)) for a, z in pieces if z - a >= 0.5 - _EPS]
    return out


def _only_bars(notes: list[dict], out: dict, nums: set[int]) -> list[dict]:
    """The notes that begin in the measures with these numbers (cut at the end of the last one)."""
    ms = out["measures"]
    spans = [(m["start"], m["start"] + m["length"]) for m in ms if isinstance(m.get("number"), int) and m["number"] in nums]
    kept = []
    for n in notes:
        span = next(((a, z) for a, z in spans if a - _EPS <= n["start"] < z - _EPS), None)
        if span is None:
            continue
        z = span[1]
        while True:   # through the following chosen measures
            nxt = next((b for a, b in spans if abs(a - z) < _EPS), None)
            if nxt is None:
                break
            z = nxt
        kept.append(dict(n, dur=round(min(n["dur"], z - n["start"]), 6)))
    return kept


def _clean_under_choir(out: dict) -> tuple[int, int]:
    """While the choir sings, the piano stays out of its way, as an arranger writes it: a piano note that
    rubs at half a step against a note the choir sings at the same time is cut where the rub begins (or
    left out, if it rubs from its start); and the right hand's chord notes that rise above the melody (the
    soprano, by more than a whole tone) go down an octave, so the tune stays on top. The melody the piano
    plays on purpose (`mel`) is not touched. Returns (notes cut or left out, notes moved down)."""
    sung = [n for v in out["voices"] if v["id"] in VOICES for n in v["notes"]]
    sop = next((v["notes"] for v in out["voices"] if v["id"] == "soprano"), [])
    piano = out["voices"][-1]["notes"] if out["voices"] and out["voices"][-1]["id"] == "piano" else None
    if piano is None or not sung:
        return 0, 0
    sung.sort(key=lambda n: n["start"])
    starts = [n["start"] for n in sung]
    import bisect
    cut = moved = 0
    keep = []
    lefts = [n for n in piano if n.get("hand") == "lh"]
    rights: dict = {}
    for n in piano:
        if n.get("hand") == "rh" and not n.get("mel"):
            rights.setdefault(round(n["start"], 4), []).append(n)
    for n in piano:
        if n.get("mel"):
            keep.append(n)
            continue
        a, z = n["start"], n["start"] + n["dur"]
        # the sung notes that sound during this note (started before it or during it)
        hi = bisect.bisect_left(starts, z - _EPS)
        rub = None
        for x in sung[:hi]:
            if x["start"] + x["dur"] <= a + _EPS:
                continue
            if (n["midi"] - x["midi"]) % 12 in (1, 11):
                t = max(a, x["start"])
                rub = t if rub is None else min(rub, t)
        if rub is not None:
            cut += 1
            if rub - a < 0.25 - _EPS:
                continue   # it rubs from the start: left out
            n = dict(n, dur=round(rub - a, 6))
        if n.get("hand") == "rh" and not n.get("fill"):
            top = [x["midi"] for x in sop if x["start"] <= a + _EPS < x["start"] + x["dur"]]
            if top and n["midi"] > max(top) + 2:
                lh = [x["midi"] for x in lefts if x["start"] <= a + _EPS < x["start"] + x["dur"]]
                if n["midi"] - 12 >= max(lh + [52]) + 1:
                    n = dict(n, midi=n["midi"] - 12)
                    moved += 1
                elif sum(1 for x in rights.get(round(a, 4), ()) if x["midi"] <= max(top) + 2) >= 2:
                    moved += 1
                    continue   # no room under the tune: the chord does without it (two notes are left)
        keep.append(n)
    # an octave moved down can land on a note already there: once is enough
    seen, out_notes = set(), []
    for n in keep:
        k = (round(n["start"], 4), n["midi"])
        if k in seen and not n.get("mel"):
            continue
        seen.add(k)
        out_notes.append(n)
    out["voices"][-1]["notes"] = out_notes
    return cut, moved


def _instruments(out: dict, lead: str = "piano", extras=(), descant: bool = False, stagger: bool = False,
                 where: dict | None = None, relay: bool = False, parts: bool = False) -> dict:
    """The organ instead of the piano, and the instruments that join it (strings, flute, a soft organ).
    `where` {instrument: {mode: auto|all|bars, bars: "1-10, 22-33"}}: «auto» as the program plays them
    (the flute only where the choir is silent, the descant only in the last stanza…), «all» everywhere
    (the flute also over the choir, with a quiet second melody), «bars» only in those measures (with
    what «all» plays there)."""
    where = where or {}

    def mode(x: str) -> tuple[str, set[int]]:
        w = where.get(x) or {}
        m, nums = w.get("mode", "auto"), _bar_numbers(w.get("bars"))
        if m not in WHERE or (m == "bars" and not nums):
            m = "auto"
        return m, nums

    lead = lead if lead in LEADS else "piano"
    extras = [x for x in EXTRAS if x in set(extras or ()) and not (x == "organ" and lead == "organ")]
    out["accomp"]["lead"], out["accomp"]["extras"] = lead, extras
    piano = out["voices"][-1]
    n_voices = len(out["voices"])
    # what the lead plays, also where the user silenced it (a cappella stanzas, measures without piano):
    # the strings, the flute and the soft organ still play there (the user: «se me quita todo el acompañamiento»)
    every = [dict(n) for n in piano["notes"]]
    for n in piano["notes"]:
        n.pop("quiet", None)
    piano["notes"] = [n for n, e in zip(piano["notes"], every) if not e.get("quiet")]
    if lead == "organ":
        piano["name"], piano["inst"] = "Órgano (pista)", "organ"
        # the organ holds: notes struck again right away are joined, the lowest bass goes to the pedals
        chords = [n for n in piano["notes"] if n.get("hand") == "rh" and not n.get("mel") and not n.get("fill")]
        piano["notes"] = _held([[(n["start"], n["start"] + n["dur"], n["midi"]) for n in chords]], 0.5, "rh") + \
            [dict(n, inst="pedal") if n["midi"] <= 51 and n.get("hand") == "lh" else n
             for n in piano["notes"] if not any(n is c for c in chords)]
    if not extras:
        return out
    segs = _chord_timeline(every, out["measures"])
    scale = _stanza_scale(out)
    both = "strings" in extras and "organ" in extras   # together: the organ low and close, the strings above it
    if "flute" in extras:
        fl = _flute(every, _sung(out))
        if fl:
            taken = {(n["start"], n["dur"]) for n in fl}
            piano["notes"] = [n for n in piano["notes"] if not (n.get("mel") and (n["start"], n["dur"]) in taken)]
        fm, fnums = mode("flute")
        tune = [(n["start"], n["start"] + n["dur"]) for n in fl]
        # where the choir holds or breathes at a phrase's end, the flute answers it (the piano's run is hers);
        # playing everywhere it has its own line there: the piano keeps its runs
        runs = [n for n in piano["notes"] if n.get("fill")] if fm == "auto" and not parts else []
        runs += [n for n in every if n.get("fill") and n.get("quiet")] if fm == "auto" and not parts else []
        if descant and runs:   # in the last stanza the flute sings the descant: the piano keeps its runs there
            starts = out.get("stanzas") or [0]
            last_a = out["measures"][starts[-1]]["start"] if starts[-1] < len(out["measures"]) else 0
            runs = [n for n in runs if n["start"] < last_a - _EPS]
        if runs:
            up = 12 if min(n["midi"] for n in runs) < 67 else 0
            fl += [dict(_note(n["start"], n["dur"], n["midi"] + up, 0.5, "rh"), inst="flute") for n in runs]
            gone = {id(n) for n in runs}
            piano["notes"] = [n for n in piano["notes"] if id(n) not in gone]
        if fm != "auto":   # everywhere (or in the chosen measures): a quiet second melody over the choir and
            # over the piano, except where the flute already plays the tune
            fl += [dict(n, inst="flute", vel=0.42) for n in _minus(_descant(segs, out, 72, 86, everywhere=True), tune)]
        elif descant:
            fl += [dict(n, inst="flute") for n in _descant(segs, out, 72, 86)]
        if fm == "bars":
            fl = _only_bars(fl, out, fnums)
        if fl:
            out["voices"].append({"id": "flute", "name": "Flauta", "inst": "flute", "notes": fl, "words": []})
    if "strings" in extras:
        st = _strings(segs, scale, *((64, 84) if both else (57, 77)), out["measures"])
        if descant and "flute" not in extras:   # the violins sing it, a little louder than the chords
            st += [dict(n, vel=0.4) for n in _descant(segs, out, 69, 84)]
        sm, snums = mode("strings")
        if stagger and sm == "auto":
            st = _from_second(st, out)
        if sm == "bars":
            st = _only_bars(st, out, snums)
        out["voices"].append({"id": "strings", "name": "Cuerdas", "inst": "strings", "notes": st, "words": []})
    if "organ" in extras:
        pad = _organ_pad(segs, scale, *((48, 66) if both else (53, 72)))
        om, onums = mode("organ")
        if stagger and om == "auto":
            pad = _from_second(pad, out)
        if om == "bars":
            pad = _only_bars(pad, out, onums)
        out["voices"].append({"id": "organ", "name": "Órgano suave", "inst": "organ", "notes": pad, "words": []})
    _orchestra(out, extras, every, segs, scale, mode)
    if parts:   # the parts written as in the orchestral arrangements (`_answers`, `_cell`, `_brass_climax`)
        out["accomp"]["answers"] = _answers(out, piano, every, extras, descant, where)
        for v in out["voices"][n_voices:]:
            if v["id"] in ("bassoon", "tuba"):
                v["notes"] = _cell(v["notes"], out["measures"])
            elif v["id"] == "strings":
                v["notes"] = _cell(v["notes"], out["measures"], low=55)   # the cellos
            elif v["id"] in ("trumpet", "trombone") and (where.get(v["id"]) or {}).get("mode", "auto") == "auto":
                _brass_climax(out, v)
    if relay:   # the introduction's motive passed from one instrument to another
        out["accomp"]["relayed"] = _relay(out, list(extras))
    # they end with the piano: what reaches the last bar keeps sounding while the last chord rings
    ms = out["measures"]
    if ms and piano["notes"]:
        bar_end = ms[-1]["start"] + ms[-1]["length"]
        ring = max(n["start"] + n["dur"] for n in piano["notes"])
        for v in out["voices"][n_voices:]:
            for n in v["notes"]:
                if n["start"] + n["dur"] >= bar_end - 0.26 and ring > n["start"] + n["dur"]:
                    n["dur"] = round(ring - n["start"], 6)
    return out


_RANGES = {"flute": (72, 96), "oboe": (60, 88), "clarinet": (52, 86), "piano": (60, 84)}


def _relay(out: dict, extras: list[str]) -> int:
    """In the introduction the tune passes from one instrument to another, as in «Creado para tu gloria»:
    each repetition of the motive (a measure of the introduction, two when it has eight) goes to the next
    melody instrument (flute, oboe, clarinet; with only one of them, it answers the piano). The notes are
    moved by octaves into each one's range. Returns how many times it changed hands."""
    ms = out["measures"]
    intro = [m for m in ms if m.get("intro")]
    if not intro:
        return 0
    z = intro[-1]["start"] + intro[-1]["length"]
    names = {"flute": "Flauta", "oboe": "Oboe", "clarinet": "Clarinete"}
    winds = [x for x in ("flute", "oboe", "clarinet") if x in extras]
    for x in winds:   # (one that had nothing to play yet gets its voice now)
        if not any(v["id"] == x for v in out["voices"]):
            out["voices"].append({"id": x, "name": names[x], "inst": x, "notes": [], "words": []})
    voices = {v["id"]: v for v in out["voices"]}
    owner = next((x for x in winds if any(n.get("tune") and n["start"] < z - _EPS for n in voices[x]["notes"])), None)
    if owner is None:
        out["voices"] = [v for v in out["voices"] if v["notes"] or not v.get("inst")]
        return 0
    players = [owner] + [x for x in winds if x != owner]
    if len(players) == 1:
        players.append("piano")
    tune = [n for n in voices[owner]["notes"] if n.get("tune") and n["start"] < z - _EPS]
    chunk = 2 if len(intro) >= 8 else 1
    k_of = lambda t: next((i for i, m in enumerate(intro) if m["start"] - _EPS <= t < m["start"] + m["length"] - _EPS), 0)
    moved, last = 0, None
    keep = []
    for n in tune:
        who = players[(k_of(n["start"]) // chunk) % len(players)]
        if last is not None and who != last:
            moved += 1
        last = who
        if who == owner:
            keep.append(n)
            continue
        lo, hi = _RANGES[who]
        x = n["midi"]
        while x < lo:
            x += 12
        while x > hi:
            x -= 12
        if who == "piano":
            voices["piano"]["notes"].append(dict(_note(n["start"], n["dur"], x, 0.5, "rh"), mel=True))
        else:
            voices[who]["notes"].append(dict(n, midi=x, inst=who))
    gone = {id(n) for n in tune} - {id(n) for n in keep}
    voices[owner]["notes"] = [n for n in voices[owner]["notes"] if id(n) not in gone]
    out["voices"] = [v for v in out["voices"] if v["notes"] or not v.get("inst")]
    return moved


def _orchestra(out: dict, extras: list[str], every: list[dict], segs: list[dict], scale, mode) -> None:
    """Woodwinds, brass, harp and timpani, each one with its own job, entering as the hymn grows (as a hymn
    is orchestrated: few at first, everybody in the last stanza): «auto» does that; «all» plays its part
    from the beginning; «bars» only in the measures given."""
    stz = _stanza_spans(out)
    ms = out["measures"]
    end = ms[-1]["start"] + ms[-1]["length"] + 64 if ms else 0.0
    later = [(stz[1][0] if len(stz) > 1 else 0.0, end)]   # from the second stanza (a single one: all of it)
    last = [(stz[-1][0] if len(stz) > 1 else 0.0, end)]
    middle = stz[1:-1] if len(stz) > 2 else stz[1:2] if len(stz) == 2 else []
    outside = []   # introduction, interludes, ending: where the choir is silent
    t = 0.0
    for a, z in stz:
        if a > t + _EPS:
            outside.append((t, a))
        t = z
    outside.append((t, end))
    piano = next(v for v in out["voices"] if v["id"] == "piano")
    owner = next((x for x in ("flute", "oboe", "clarinet") if x in extras), None)
    names = {"harp": "Arpa", "oboe": "Oboe", "clarinet": "Clarinete", "bassoon": "Fagot", "horn": "Cornos",
             "trumpet": "Trompetas", "trombone": "Trombones", "tuba": "Tuba", "timpani": "Timbales"}
    for x in ("harp", "oboe", "clarinet", "bassoon", "horn", "trumpet", "trombone", "tuba", "timpani"):
        if x not in extras:
            continue
        m, nums = mode(x)
        if x == "harp":
            ns, auto = _harp(segs, scale, ms), outside
        elif x in ("oboe", "clarinet"):
            tune = []
            if owner == x:   # the melody where the piano plays it alone, as the flute does
                tune = [dict(n, inst=x) for n in _flute(every, _sung(out))]
                taken = {(n["start"], n["dur"]) for n in tune}
                piano["notes"] = [n for n in piano["notes"] if not (n.get("mel") and (n["start"], n["dur"]) in taken)]
            spans = [(n["start"], n["start"] + n["dur"]) for n in tune]
            if x == "oboe":   # a quiet second line over the choir in the stanzas between
                line = [dict(n, vel=0.36) for n in _minus(_descant(segs, out, 64, 81, everywhere=True), spans)]
                ns, auto = tune + line, None
                if m == "auto":
                    ns = tune + _inside(line, middle)
            else:   # an inner voice, held
                line = _minus(_section(segs, scale, 55, 70, 1, 0.3), spans)
                ns, auto = tune + line, None
                if m == "auto":
                    ns = tune + _inside(line, later)
        elif x == "bassoon":
            ns, auto = _bass_part(segs, scale, 36, 0.32), later
        elif x == "horn":
            # in the middle, under the trumpets (with only two stanzas, in both: they are the first brass)
            ns, auto = _section(segs, scale, 50, 69, 2, 0.28, top=False), later if len(stz) > 2 else None
        elif x == "trumpet":
            ns, auto = _section(segs, scale, 64, 81, 2, 0.3), last
        elif x == "trombone":
            ns, auto = _section(segs, scale, 45, 62, 2, 0.28), last
        elif x == "tuba":
            ns, auto = _bass_part(segs, scale, 29, 0.4), last
        else:
            ns, auto = _timpani(out, segs, everywhere=m != "auto"), None
        if m == "auto" and auto is not None:
            ns = _inside(ns, auto)
        if m == "bars":
            ns = _only_bars(ns, out, nums)
        for n in ns:
            n["inst"] = x
        if ns:
            out["voices"].append({"id": x, "name": names[x], "inst": x, "notes": ns, "words": []})


# ---------------------------------------------------------------- parts written as in the orchestral arrangements
_WINDS = ("flute", "oboe", "clarinet")


def _voice(out: dict, x: str, name: str) -> dict:
    v = next((v for v in out["voices"] if v["id"] == x), None)
    if v is None:
        v = {"id": x, "name": name, "inst": x, "notes": [], "words": []}
        out["voices"].append(v)
    return v


def _answers(out: dict, piano: dict, every: list[dict], extras: list[str], descant: bool, where: dict) -> int:
    """The piano's runs where the choir holds or breathes pass from one woodwind to the next (flute, oboe,
    clarinet in turn), as the answers in «Nuestro Dios»; with a descant, the last stanza's stay with the piano."""
    winds = [x for x in _WINDS if x in extras and (where.get(x) or {}).get("mode", "auto") == "auto"]
    if not winds:
        return 0
    runs = [n for n in piano["notes"] if n.get("fill")] + [n for n in every if n.get("fill") and n.get("quiet")]
    if descant:
        starts = out.get("stanzas") or [0]
        last_a = out["measures"][starts[-1]]["start"] if starts[-1] < len(out["measures"]) else 0
        runs = [n for n in runs if n["start"] < last_a - _EPS]
    runs.sort(key=lambda n: n["start"])
    groups, end = [], None
    for n in runs:
        if end is None or n["start"] > end + 0.01:
            groups.append([])
        groups[-1].append(n)
        end = n["start"] + n["dur"]
    names = {"flute": "Flauta", "oboe": "Oboe", "clarinet": "Clarinete"}
    for i, g in enumerate(groups):
        x = winds[i % len(winds)]
        lo, hi = _RANGES[x]
        shift = 0
        while min(n["midi"] for n in g) + shift < lo:
            shift += 12
        while max(n["midi"] for n in g) + shift > hi and min(n["midi"] for n in g) + shift - 12 >= lo:
            shift -= 12
        _voice(out, x, names[x])["notes"] += [dict(_note(n["start"], n["dur"], n["midi"] + shift, 0.48, "rh"), inst=x)
                                              for n in g]
    gone = {id(n) for n in runs}
    piano["notes"] = [n for n in piano["notes"] if id(n) not in gone]
    return len(groups)


def _cell(notes: list[dict], measures: list[dict], low: int | None = None) -> list[dict]:
    """The rhythm the low instruments share in the arrangements: a long bass note becomes ♩. ♪ (and 𝅗𝅥) in
    4/4 and 2/4, 𝅗𝅥 ♩ in 3/4, ♩ ♪ on each dotted beat in 6/8; only the notes at or under `low`."""
    out = []
    for n in notes:
        m = _measure_at(measures, n["start"])
        comp = _compound(m["time"])
        beat = beat_q(m["time"])
        if (low is not None and n["midi"] > low) or n["dur"] < (1.5 if comp else 2) - _EPS:
            out.append(n)
            continue
        if comp:
            cut = [(1.0, 0.5)]
        elif int(m["time"][0]) == 3 and beat == 1:
            cut = [(2.0, 1.0)]
        else:
            cut = [(1.5, 0.5)]
        t, z = n["start"], n["start"] + n["dur"]
        while t < z - _EPS:
            four = not comp and int(m["time"][0]) == 4 and z - t >= 4 - _EPS   # a whole measure: ♩. ♪ 𝅗𝅥
            for k, d in enumerate((1.5, 0.5, 2.0) if four else cut[0]):
                if t >= z - _EPS:
                    break
                e = min(d, z - t)
                out.append(dict(n, start=round(t, 6), dur=round(e, 6), vel=round(n["vel"] * (1 if k == 0 else 0.8), 3)))
                t += e
    return out


def _brass_climax(out: dict, voice: dict) -> None:
    """Trumpets and trombones in the last stanza: silent in its first half, then they join the choir's
    rhythm (their chord struck again on each attack of the melody), as the brass enter at the climax."""
    stz = _stanza_spans(out)
    if not stz:
        return
    a, z = stz[-1]
    ms = out["measures"]
    inside = [k for k, m in enumerate(ms) if a - _EPS <= m["start"] < z - _EPS]
    if not inside:
        return
    mid = ms[inside[len(inside) // 2]]["start"]
    sop = next((v["notes"] for v in out["voices"] if v["id"] == "soprano"), [])
    hits = sorted({round(n["start"], 6) for n in sop if mid - _EPS <= n["start"] < z - _EPS})
    notes = []
    for n in voice["notes"]:
        if a - _EPS <= n["start"] < mid - _EPS:
            continue
        if not (mid - _EPS <= n["start"] < z - _EPS):
            notes.append(n)
            continue
        e = n["start"] + n["dur"]
        cuts = [n["start"]] + [h for h in hits if n["start"] + _EPS < h < e - _EPS] + [e]
        for i in range(len(cuts) - 1):
            notes.append(dict(n, start=round(cuts[i], 6), dur=round(cuts[i + 1] - cuts[i], 6),
                              vel=round(n["vel"] * (1.12 if i == 0 else 0.95), 3)))
    voice["notes"] = notes


OPENINGS = {"suave": "Suave (crece poco a poco)", "acorde": "Con un acorde antes", "directo": "Directo",
            "bajo": "Con el bajo que baja (antes de la introducción)",
            "dominante": "Sobre la dominante (los acordes suben y crecen)",
            "tonica": "Sobre la tónica (I – ii – ♭VII – IV – iv – I, tranquilo)",
            "crece": "Crece desde muy suave (acordes largos sobre la tónica, I – IV/I – I – IV/I – I – V7)"}


def _shift_all(data: dict, length: float) -> None:
    """Everything (measures, notes, words) `length` quarter notes later."""
    for m in data["measures"]:
        m["start"] = round(m["start"] + length, 6)
    for v in data["voices"]:
        for n in v["notes"]:
            n["start"] = round(n["start"] + length, 6)
        for w in v.get("words", []):
            w["start"] = round(w["start"] + length, 6)


def _opening(data: dict, kind: str, default_key: int) -> dict:
    """How the track begins, so it does not come in all at once («entra de golpe»). «suave»: the first
    chord broken from the bass up and the first two measures growing from soft to the track's level;
    «acorde»: before that, one measure with the key's chord, broken and left to ring (the choir hears its
    key); «directo»: as it is."""
    if _MINOR.get() and kind in ("bajo", "dominante", "tonica", "crece"):   # (major plans: a minor hymn
        kind = "suave"                                                          # begins softly instead)
    data["accomp"]["opening"] = kind
    piano = data["voices"][-1]["notes"]
    if kind == "directo" or not piano or not data["measures"]:
        return data
    ms = data["measures"]
    if kind == "bajo":
        return _falling_bass(data, default_key)
    if kind in ("dominante", "tonica", "crece"):
        return _pedal_opening(data, kind, default_key)
    if kind == "acorde":
        m0 = ms[0]
        length = m0["time"][0] * 4 / m0["time"][1]
        _shift_all(data, length)
        key = m0.get("key", default_key)
        tonic = _home(key)
        one = {tonic, (tonic + _third()) % 12, (tonic + 7) % 12}
        first = [n for n in piano if n["start"] < ms[0]["start"] + _EPS and n.get("hand") != "lh"]
        prev = sorted(n["midi"] for n in first) or None
        chord = [_note(0, length, x, 0.4 + (0.06 if i == 0 else 0), "lh")
                 for i, x in enumerate(sorted(_bass_octave(43 + (tonic - 43) % 12)))]
        chord += [_note(0, length, x, 0.4, "rh") for x in _led(one, prev)]
        for i, n in enumerate(sorted(chord, key=lambda n: n["midi"])):
            n["roll"] = i
        data["voices"][-1]["notes"] = chord + piano
        data["measures"] = [dict(m0, start=0.0, length=round(length, 6), number="inicio", silent=True,
                                 intro=True, interlude=False, coda=False, muted=False)] + ms
        data["stanzas"] = [k + 1 for k in data.get("stanzas", [])]
        data["accomp"]["intro_measures"] = data["accomp"].get("intro_measures", 0) + 1
        ms = data["measures"]
        a = ms[1]["start"]
    else:
        a = ms[0]["start"]
    # the music after the opening grows in over its first two measures (one if they are long)
    k = 1 if kind == "acorde" else 0
    span = sum(m["length"] for m in ms[k:k + (2 if ms[k]["length"] <= 4 + _EPS else 1)])
    notes = data["voices"][-1]["notes"]
    starts = sorted({n["start"] for n in notes if n["start"] >= a - _EPS})
    for n in notes:
        if a - _EPS <= n["start"] < a + span - _EPS:
            n["vel"] = round(n["vel"] * (0.5 + 0.5 * (n["start"] - a) / span), 3)
    if kind == "suave" and starts:   # the first chord broken from the bass up
        for i, n in enumerate(sorted((n for n in notes if abs(n["start"] - starts[0]) < _EPS),
                                     key=lambda n: n["midi"])):
            n.setdefault("roll", i)
    return data


def _add_seconds(out: dict, ends: list[int]) -> int:
    """The added second (ninth) on the major chords of the key's own colours (I, IV, ♭VII, ♭VI, ♭III) where
    the piano links one part to the next: where the choir is silent (introduction, interludes, the way
    in, the ending) and under the choir's last chord of each stanza. Neighbouring chords then share
    notes (in F: F2 and E♭2 share F and G), so the changes are smooth, as the arrangements write them
    («B♭2 – B♭2/C – F»). Held softly inside the chord; never a half step from anything that sounds
    with it (the choir, the melody, a run). Returns how many it added."""
    ms = out["measures"]
    piano = next(v for v in out["voices"] if v["id"] == "piano")["notes"]
    voices = [v["notes"] for v in out["voices"] if v["id"] in VOICES]
    last_bars = [(ms[k]["start"], ms[k]["start"] + ms[k]["length"]) for k in ends if k < len(ms)]
    live = [n for n in piano if not n.get("quiet")]
    added = []
    for seg in _chord_timeline(live, ms):
        t, z = seg["start"], seg["end"]
        if z - t < 1 - _EPS:
            continue
        singing = [n for v in voices for n in v if n["start"] < z - _EPS and n["start"] + n["dur"] > t + _EPS]
        if singing and not any(a - _EPS <= t < b - _EPS for a, b in last_bars):
            continue   # the choir sings here (only its stanza's last chord gets it)
        if any(n["start"] > t + _EPS for n in singing):
            continue   # (the choir moves: not a held chord)
        named = name_chord(set(seg["pcs"]), seg["bass"])
        if not named or named[1] != "M" or set(seg["pcs"]) != {(named[0] + i) % 12 for i in (0, 4, 7)}:
            continue
        root = named[0]
        tonic = _home(_key_at(ms, t, out.get("key", 0)))
        if (root - tonic) % 12 not in (0, 5, 10, 8, 3):
            continue
        two = (root + 2) % 12
        near = [n["midi"] for n in live if n["start"] < z - _EPS and n["start"] + n["dur"] > t + _EPS] + \
               [n["midi"] for n in singing]
        if any(min((x - two) % 12, (two - x) % 12) in (0, 1) for x in near):
            continue   # (a half step from something, or already there: the final chord's ninth)
        rh = [n["midi"] for n in live if n.get("hand") == "rh" and n["start"] <= t + _EPS < n["start"] + n["dur"]]
        top = max(rh) if rh else 72
        x = next((y for y in range(min(top - 1, 71), 57, -1) if y % 12 == two and y not in near), None)
        if x is None:
            continue
        added.append(_note(t, z - t, x, 0.3, "rh"))
    piano += added
    piano.sort(key=lambda n: (n["start"], n["midi"]))
    return len(added)


def _no_gaps(out: dict, interludes: bool = True) -> int:
    """The track flows: where nothing would sound (the choir rests in the middle of a stanza, a solo
    the harmony could not read…) the chord before is held until the next one. Not in the measures the
    user left without piano (`muted`). Returns how many gaps it filled."""
    ms = out["measures"]
    piano = next(v for v in out["voices"] if v["id"] == "piano")["notes"]
    live = sorted((n for n in piano if not n.get("quiet")), key=lambda n: n["start"])
    if not live:
        return 0
    # silent on purpose: measures without piano, a cappella stanzas (their notes are kept `quiet`), and the
    # measures between stanzas when the user asked for no interludes
    muted = []
    for m in ms:
        if m.get("muted") or (m.get("silent") and not interludes and not m.get("intro") and not m.get("coda")):
            a, z = m["start"], m["start"] + m["length"]
            if muted and abs(muted[-1][1] - a) < _EPS:
                muted[-1] = (muted[-1][0], z)
            else:
                muted.append((a, z))
    gaps, t = [], live[0]["start"]
    for n in sorted(piano, key=lambda n: n["start"]):   # (the quiet notes count: silent there on purpose)
        if n["start"] > t + 0.26:
            gaps.append((t, n["start"]))
        t = max(t, n["start"] + n["dur"])
    added = 0
    for a, z in gaps:
        if any(x - _EPS <= a and z <= y + _EPS for x, y in muted):
            continue
        before = [n for n in live if n["start"] < a - _EPS and n["start"] + n["dur"] > a - 0.75]
        if not before:
            continue
        last = max(n["start"] for n in before)
        chord = [n for n in before if n["start"] >= last - 1 - _EPS]
        seen = set()
        for n in chord:
            if n["midi"] in seen:
                continue
            seen.add(n["midi"])
            piano.append(dict(_note(a, z - a, n["midi"], round(n["vel"] * 0.8, 3), n.get("hand")), hold=True,
                              **({"ch": n["ch"]} if n.get("ch") else {})))
        added += 1
    piano.sort(key=lambda n: (n["start"], n["midi"]))
    return added


def _held_top(prev: list[int] | None, tonic: int) -> int:
    """The key's note for the top of the right hand, near where the last chord was (G4–F5)."""
    ref = max(prev) if prev else 72
    return min((x for x in range(67, 79) if x % 12 == tonic), key=lambda x: abs(x - ref))


def _inner(pcs: set[int], prev: list[int], top: int) -> list[int]:
    """Two notes of the chord under a held top note, moving as little as possible from the last ones."""
    pcs = set(pcs) or {top % 12}
    cands = []
    for a in range(top - 12, top):
        for b in range(a + 1, top):
            if a % 12 in pcs and b % 12 in pcs and (len(pcs) < 2 or a % 12 != b % 12):
                cands.append([a, b])
    if not cands:
        return []
    if not prev:
        return min(cands, key=lambda v: abs(top - 4 - v[1]))
    return min(cands, key=lambda v: (sum(min(abs(x - y) for y in prev) for x in v), -v[1]))


def _ending(kind: str, full: list[dict], segs: list[dict], measures: list[dict], last: int,
            default_key: int, colors: bool = False, first_end: int | None = None,
            shift: int = 0, sung_last: float | None = None) -> tuple[list[dict], list[dict]]:
    """The piano's last words after the choir's final chord, and the measures they take.
    «amen»: IV → iv → I (the plagal «Amen», warmed by the minor fourth); «largo»: the final chord again,
    broken from the bass up and left to ring; «frase»: the last phrase once more, then that chord;
    «prestado»: ♭VII → ♭VI → ♭VII → I, chords borrowed from the minor key.
    In a minor hymn the fourth is minor, the second half-diminished, the sixth flat; «prestado» (borrowed from
    the minor: it already is) becomes the «Amen» and «grande» the strong ending; the «Amen» goes ♭VI → iv → i."""
    minor = _MINOR.get()
    if minor:
        kind = {"prestado": "amen", "grande": "fuerte"}.get(kind, kind)
    q4 = 3 if minor else 4   # the third of the fourth (iv in minor)
    sx = 8 if minor else 9   # the sixth over the tonic (♭6 in minor)
    m = measures[last]
    key = m.get("key", default_key)
    tonic = _home(key)
    beat = beat_q(m["time"])
    t0 = m["start"] + m["length"]
    count = {"amen": 2, "largo": 1, "frase": 3, "inicio": 4, "alto": 2, "prestado": 3, "pedal": 4, "fuerte": 2,
             "grande": 5, "apaga": 4, "vaiven": 3, "dominante": 4, "amen_largo": 3, "lejos": 3, "subida": 2,
             "coro": 1}[kind]
    if kind == "prestado" and m["length"] <= 2 + _EPS:
        count = 4
    if kind in ("grande", "apaga", "vaiven", "dominante", "amen_largo", "lejos") and m["length"] <= 2 + _EPS:   # (one chord a measure)
        count = {"grande": 9, "apaga": 6, "vaiven": 5, "dominante": 6, "amen_largo": 5, "lejos": 5}[kind]
    if kind == "subida" and m["length"] <= 2 + _EPS:
        count = 3
    if kind in ("frase", "inicio") and m["length"] <= 2 + _EPS:
        count = 5 if kind == "frase" else 8
    coda = [dict(m, start=round(t0 + i * m["length"], 6), number="final", silent=True, coda=True, muted=False,
                 interlude=False, intro=False) for i in range(count)]
    final_seg = next((s for s in reversed(segs) if s["start"] < t0 - _EPS), None)
    prev = _led(chord_tones(final_seg), None) if final_seg else None

    def chord(t: float, dur: float, pcs: set[int], root: int, vel: float, roll: bool = False) -> list[dict]:
        nonlocal prev
        rh = _led(pcs, prev)
        prev = rh
        out = [_note(t, dur, x, vel + 0.08 if i == 0 else vel, "lh")
               for i, x in enumerate(sorted(_bass_octave(43 + (root - 43) % 12)))]
        out += [_note(t, dur, x, vel, "rh") for x in rh]
        if roll:   # broken from the bass up, quickly (the player and the MIDI spread them a little)
            for i, n in enumerate(sorted(out, key=lambda n: n["midi"])):
                n["roll"] = i
        return out

    one = {tonic, (tonic + _last_third()) % 12, (tonic + 7) % 12}
    ring = 2 * m["length"]   # the last chord keeps sounding after the last bar
    notes: list[dict] = []
    if kind == "amen":
        four = (tonic + 5) % 12
        half = max(1, round(m["length"] / beat / 2)) * beat
        if half >= m["length"] - _EPS:
            half = m["length"] / 2
        if minor:   # ♭VI → iv → i: the tonic held through all three (the sixth's third, the fourth's fifth)
            r6 = (tonic + 8) % 12
            notes += chord(t0, half, {r6, (r6 + 4) % 12, (r6 + 7) % 12}, r6, 0.5)
        else:
            notes += chord(t0, half, {four, (four + 4) % 12, tonic}, four, 0.5)
        notes += chord(t0 + half, m["length"] - half, {four, (four + 3) % 12, tonic}, four, 0.46)
        notes += chord(t0 + m["length"], ring, one, tonic, 0.5, roll=True)
    elif kind == "largo":
        notes += chord(t0, ring, one, tonic, 0.52, roll=True)
    elif kind == "coro":   # as the pianists of 30 arrangements end (measured, 2026-12-07): no new chords; they
        # strike the choir's last chord with it, keep moving under it while it holds (the chord broken in
        # eighths, half a beat after), and finish about a measure after the choir, the chord rolled and let ring
        lo = t0 - m["length"] if sung_last is None else min(sung_last, t0)
        pcs = chord_tones(final_seg) if final_seg else one
        root = final_seg["root"] if final_seg else tonic
        held = t0 - lo
        rh = _led(pcs, None, 55, 72)
        prev = rh
        if held >= 2 * beat - _EPS:   # under the choir's held chord, then the last measure alone
            notes += [_note(lo, held, x, 0.44 if i == 0 else 0.38, "lh")
                      for i, x in enumerate(sorted(_bass_octave(43 + (root - 43) % 12)))]
            notes += [_note(lo, 0.5, x, 0.38, "rh") for x in rh]   # struck with the choir
            run_from, run_to = lo + 0.5, t0
        else:   # it hardly holds: the chord, and the run in the first half of the measure after
            notes += [_note(lo, held, x, 0.44, "lh") for x in sorted(_bass_octave(43 + (root - 43) % 12))]
            notes += [_note(lo, held, x, 0.38, "rh") for x in rh]
            run_from, run_to = t0, t0 + max(beat, round(m["length"] / beat / 2) * beat)
        steps = [x for x in range(min(rh), 88) if x % 12 in pcs]
        n_run = int(round((run_to - run_from) / 0.5))
        for i in range(n_run):   # rising, then turning down near the top, softer and softer
            k = i if i < len(steps) else 2 * (len(steps) - 1) - i
            x = steps[max(0, min(len(steps) - 1, k))]
            vel = round(0.4 - 0.1 * i / max(1, n_run), 3)
            notes.append(_note(run_from + i * 0.5, 0.5, x, vel, "rh" if x >= 60 else "lh"))
        end = coda[-1]["start"] if run_to <= t0 + _EPS else run_to
        notes += chord(end, ring, pcs, root, 0.42, roll=True)
    elif kind == "prestado":   # chords borrowed from the minor key, as two of the arrangements end:
        # (I) → ♭VII → ♭VI → ♭VII → I (in F: E♭ – D♭ – E♭ – F), the bass by whole steps, the last chord rolled.
        # Smooth, not a jolt: the key's note stays on top the whole time (♭VII with its ninth has it, ♭VI
        # has it), only the inner voices move, by the smallest step (common tones, as Callipari teaches)
        seven, six = (tonic + 10) % 12, (tonic + 8) % 12
        L = m["length"]
        # the choir's last chord goes on first in the piano (no jolt right after the choir stops), then
        # ♭VII – ♭VI – ♭VII
        half = max(1, round(L / beat / 2)) * beat
        if half >= L - _EPS:
            half = L / 2
        if count == 4:
            spans = [(t0, L), (t0 + L, L), (t0 + 2 * L, L / 2), (t0 + 2.5 * L, L / 2)]
        else:
            spans = [(t0, half), (t0 + half, L - half), (t0 + L, half), (t0 + L + half, L - half)]
        top = _held_top(prev, tonic)
        notes.append(_note(t0, coda[-1]["start"] - t0, top, 0.46, "rh"))
        inner = [x for x in (prev or []) if x < top]
        for (t, d), root, vel in zip(spans, (tonic, seven, six, seven), (0.44, 0.44, 0.42, 0.46)):
            inner = _inner(({root, (root + 4) % 12, (root + 7) % 12}) - {tonic}, inner, top)
            notes += [_note(t, d, x, vel, "rh") for x in inner]
            notes += [_note(t, d, x, vel + 0.06 if i == 0 else vel, "lh")
                      for i, x in enumerate(sorted(_bass_octave(43 + (root - 43) % 12)))]
        prev = inner + [top]
        notes += chord(coda[-1]["start"], ring, one, tonic, 0.5, roll=True)
    elif kind == "grande":   # a big «Amen», as a songbook ends a hymn of praise: the key's note held on top
        # while the bass falls under it (I – I/7 – vi7 – I/5), then the chords borrowed from the minor key
        # that still hold it (♭VI – iv – iiø7 – V7sus4) and the final chord, full and loud. Every chord
        # keeps the top note: it is the glue (Callipari), the bass does the moving
        L = m["length"]
        half = max(1, round(L / beat / 2)) * beat
        if half >= L - _EPS:
            half = L / 2
        if L <= 2 + _EPS:
            spans = [(t0 + i * L, L) for i in range(8)]
        else:
            spans = [(t0 + (i // 2) * L + (half if i % 2 else 0), (L - half) if i % 2 else half) for i in range(8)]
        chords = [(0, (0, 4, 7)), (11, (0, 4, 7)), (9, (9, 0, 4)), (7, (0, 4, 7)),
                  (8, (8, 0, 3)), (5, (5, 8, 0)), (2, (2, 5, 8, 0)), (7, (7, 0, 2, 5))]
        top = _held_top(prev, tonic)
        notes.append(_note(t0, coda[-1]["start"] - t0, top, 0.56, "rh"))
        inner = [x for x in (prev or []) if x < top]
        low = 48 + (tonic - 48) % 12   # the bass starts on the key's note (C3–B3) and falls
        for i, ((t, d), (b, shape)) in enumerate(zip(spans, chords)):
            vel = round(0.52 + 0.02 * i, 3)   # it grows into the last chord
            inner = _inner({(tonic + x) % 12 for x in shape} - {tonic}, inner, top)
            notes += [_note(t, d, x, vel, "rh") for x in inner]
            bass = low - (12 - b) % 12 if b else low
            notes.append(_note(t, d, bass, vel + 0.06, "lh"))
            if bass - 12 >= 28:
                notes.append(_note(t, d, bass - 12, vel, "lh"))
        prev = inner + [top]
        last_chord = chord(coda[-1]["start"], ring, one, tonic, 0.74, roll=True)
        rh_top = max(n["midi"] for n in last_chord if n["hand"] == "rh")
        if rh_top + 12 <= 88:   # the top doubled an octave up: full
            last_chord.append(dict(_note(coda[-1]["start"], ring, rh_top + 12, 0.74, "rh"), roll=len(last_chord)))
        notes += last_chord
    elif kind == "apaga":   # it fades away, as a songbook ends a quiet hymn: I – v7 swaying (the key's fifth
        # held on top: the two chords share it), softer each time, the chord held, and at last only the
        # low open fifth, very soft
        L = m["length"]
        half = max(1, round(L / beat / 2)) * beat
        if half >= L - _EPS:
            half = L / 2
        if L <= 2 + _EPS:
            spans = [(t0 + i * L, L) for i in range(5)]
        else:
            spans = [(t0, half), (t0 + half, L - half), (t0 + L, half), (t0 + L + half, L - half), (t0 + 2 * L, L)]
        fifth = (tonic + 7) % 12
        top = min((x for x in range(67, 79) if x % 12 == fifth), key=lambda x: abs(x - (max(prev) if prev else 72)))
        notes.append(_note(t0, coda[-1]["start"] - t0, top, 0.36, "rh"))
        inner = [x for x in (prev or []) if x < top]
        for i, (t, d) in enumerate(spans):
            five = i % 2 == 1
            root = fifth if five else tonic
            pcs = {root, (root + 3) % 12, (root + 7) % 12, (root + 10) % 12} if five else set(one)
            vel = round(0.4 - 0.04 * i, 3)
            inner = _inner(pcs - {fifth}, inner, top)
            notes += [_note(t, d, x, vel, "rh") for x in inner]
            notes.append(_note(t, d, 43 + (root - 43) % 12, vel + 0.04, "lh"))
        low = 36 + (tonic - 36) % 12
        notes += [_note(coda[-1]["start"], ring, x, v, "lh") for x, v in ((low, 0.26), (low + 7, 0.22), (low + 12, 0.2))]
    elif kind == "vaiven":   # it broadens, as a songbook comes to its last «Amen»: V7 – I – V7 – I, the top
        # voice climbing a step with every chord (more intensity over the same two chords, as Callipari's
        # «alternancia»), louder, slowing down (the rit. of the ending), then the chord left to ring
        L = m["length"]
        half = max(1, round(L / beat / 2)) * beat
        if half >= L - _EPS:
            half = L / 2
        if L <= 2 + _EPS:
            spans = [(t0 + i * L, L) for i in range(4)]
        else:
            spans = [(t0, half), (t0 + half, L - half), (t0 + L, half), (t0 + L + half, L - half)]
        five = (tonic + 7) % 12
        ref = max(prev) + 1 if prev else 67
        ref = min(ref, 72)
        for i, (t, d) in enumerate(spans):
            root = five if i % 2 == 0 else tonic
            pcs = list(_dominant(five)[:3]) + [five] if root == five else sorted(one)
            top = next(x for x in range(ref, ref + 12) if x % 12 in pcs)
            rest = [pc for pc in pcs if pc != top % 12][:2]
            rh = sorted(_voicing(tuple(rest), top, len(rest)) + [top])
            ref = top + 1
            vel = round(0.5 + 0.05 * i, 3)
            notes += [_note(t, d, x, vel, "rh") for x in rh]
            b = 36 + (root - 36) % 12
            notes += [_note(t, d, b, vel + 0.05, "lh"), _note(t, d, b + 12, vel, "lh")]
            prev = rh
        notes += chord(coda[-1]["start"], ring, one, tonic, 0.72, roll=True)
    elif kind == "dominante":   # a coda over the dominant in the bass, as a songbook ends a hymn: the fifth
        # held low while above it V7sus – V – ii/V – IV/V – V7, and only then the key's chord, broken and ringing
        L = m["length"]
        half = max(1, round(L / beat / 2)) * beat
        if half >= L - _EPS:
            half = L / 2
        if L <= 2 + _EPS:
            spans = [(t0 + i * L, L) for i in range(5)]
        else:
            spans = [(t0, half), (t0 + half, L - half), (t0 + L, half), (t0 + L + half, L - half), (t0 + 2 * L, L)]
        five = (tonic + 7) % 12
        shapes = [set(_dominant_sus(five)), {five, (five + 4) % 12, (five + 7) % 12},
                  {(tonic + 2) % 12, (tonic + 5) % 12, (tonic + sx) % 12},
                  {(tonic + 5) % 12, (tonic + sx) % 12, tonic}, set(_dominant(five)[:3]) | {five}]
        low = 31 + (five - 31) % 12   # G1–F♯2 … the pedal, with its octave
        for i, ((t, d), pcs) in enumerate(zip(spans, shapes)):
            vel = round(0.46 + 0.02 * i, 3)
            rh = _led(pcs, prev)
            prev = rh
            notes += [_note(t, d, x, vel, "rh") for x in rh]
        k = t0
        while k < coda[-1]["start"] - _EPS:   # the pedal struck again at each measure
            notes += [_note(k, L, low, 0.5, "lh"), _note(k, L, low + 12, 0.46, "lh")]
            k += L
        notes += chord(coda[-1]["start"], ring, one, tonic, 0.56, roll=True)
    elif kind == "fuerte":   # strong, for a hymn of praise («Nuestro Dios»): IV – V, then the chord struck
        # again in eighths with accents and held, full (the top doubled an octave up, the bass in octaves)
        L = m["length"]
        half = max(1, round(L / beat / 2)) * beat
        if half >= L - _EPS:
            half = L / 2
        five = (tonic + 7) % 12
        four = (tonic + 5) % 12

        def full(t: float, dur: float, pcs: set[int], root: int, vel: float) -> list[dict]:
            nonlocal prev
            rh = _led(pcs, prev, 60, 79)
            prev = rh
            out = [_note(t, dur, x, vel, "rh") for x in rh]
            out.append(_note(t, dur, max(rh) + 12 if max(rh) + 12 <= 88 else max(rh), vel, "rh"))
            b = 36 + (root - 36) % 12
            out += [_note(t, dur, b, vel + 0.05, "lh"), _note(t, dur, b + 12, vel, "lh")]
            return out

        notes += full(t0, half, {four, (four + q4) % 12, tonic}, four, 0.72)
        notes += full(t0 + half, L - half, {five, (five + 4) % 12, (five + 7) % 12}, five, 0.76)
        t1 = coda[-1]["start"]
        span = beat if beat > 1 + _EPS or L <= 2 + _EPS else 2 * beat
        t = t1
        while t < t1 + span - _EPS:
            accent = abs(t - t1) < _EPS or t + 0.5 >= t1 + span - _EPS
            notes += full(t, 0.5, one, tonic, 0.84 if accent else 0.7)
            t += 0.5
        notes += full(t1 + span, ring, one, tonic, 0.9)
    elif kind == "pedal":   # over a tonic pedal, as «Creado para tu gloria» begins and ends: I – IV/I – I – IV/I,
        # then IV – I; the key's note stays on top (I and IV share it), the bass holds the tonic
        four = (tonic + 5) % 12
        L = m["length"]
        half = max(1, round(L / beat / 2)) * beat
        if half >= L - _EPS:
            half = L / 2
        top = _held_top(prev, tonic)
        low = 43 + (tonic - 43) % 12
        notes += [_note(t0, 2 * L, x, 0.5 if i == 0 else 0.42, "lh") for i, x in enumerate(sorted(_bass_octave(low)))]
        notes.append(_note(t0, 3 * L, top, 0.44, "rh"))
        inner = [x for x in (prev or []) if x < top]
        four_pcs = {four, (four + q4) % 12}
        for i, (t, d, pcs) in enumerate([(t0, half, one), (t0 + half, L - half, four_pcs), (t0 + L, half, one),
                                         (t0 + L + half, L - half, four_pcs), (t0 + 2 * L, L, four_pcs)]):
            inner = _inner(pcs - {tonic}, inner, top)
            notes += [_note(t, d, x, round(0.42 - 0.02 * i, 3), "rh") for x in inner]
        notes += [_note(t0 + 2 * L, L, x, 0.42 if i == 0 else 0.36, "lh")
                  for i, x in enumerate(sorted(_bass_octave(43 + (four - 43) % 12)))]
        prev = inner + [top]
        notes += chord(coda[-1]["start"], ring, one, tonic, 0.46, roll=True)
    elif kind == "subida":   # as two of the choral arrangements end: ii7, then V7 with the right hand climbing
        # its notes in eighths, into the «primera» held high (with a fermata and rit. in the print)
        two, five = (tonic + 2) % 12, (tonic + 7) % 12
        L = m["length"]
        if len(coda) == 3:   # short measures: one chord a measure
            a2, d2, a5, d5 = t0, L, t0 + L, L
        else:
            half = max(1, round(L / beat / 2)) * beat
            if half >= L - _EPS:
                half = L / 2
            a2, d2, a5, d5 = t0, half, t0 + half, L - half
        notes += chord(a2, d2, {two, (two + 3) % 12, (two + (6 if minor else 7)) % 12, tonic}, two, 0.46)
        v7 = {five, (five + 4) % 12, (five + 7) % 12, (five + 10) % 12}
        notes += [_note(a5, d5, x, 0.5 if i == 0 else 0.44, "lh")
                  for i, x in enumerate(sorted(_bass_octave(43 + (five - 43) % 12)))]
        n_up = max(2, int(round(d5 / 0.5)))
        start = max(prev) - 5 if prev else 62
        steps = [x for x in range(start, start + 30) if x % 12 in v7][:n_up]
        for i, x in enumerate(steps):
            notes.append(_note(a5 + i * 0.5, 0.5 if i < len(steps) - 1 else d5 - i * 0.5, x,
                               round(0.4 + 0.12 * i / max(1, len(steps) - 1), 3), "rh"))
        top = steps[-1] if steps else 76
        rh = [x for x in range(top - 10, top + 6) if x % 12 in one]
        rh = [x for x in rh if x > top - 9][-4:]
        last = coda[-1]["start"]
        final = [_note(last, ring, x, 0.5, "rh") for x in rh]
        final += [_note(last, ring, x, 0.56 if i == 0 else 0.5, "lh")
                  for i, x in enumerate(sorted(_bass_octave(43 + (tonic - 43) % 12)))]
        for i, n in enumerate(sorted(final, key=lambda n: n["midi"])):
            n["roll"] = i
        notes += final
    elif kind == "alto":   # the chord climbs from the deep bass to the top of the keyboard, softer and softer,
        # and stays there, high and quiet, over the low tonic (rall. and «dim. al fine» in the arrangements)
        low = 36 + (tonic - 36) % 12
        steps = [x for x in range(low, 92) if x % 12 in one]
        n_up = max(4, int(round(m["length"] / 0.5)))
        rise = steps[:: max(1, len(steps) // n_up)][:n_up]
        end = coda[-1]["start"] + ring
        for i, x in enumerate(rise):
            t = t0 + i * (m["length"] / len(rise))
            notes.append(_note(t, end - t, x, round(0.5 - 0.15 * i / len(rise), 3), "lh" if x < 60 else "rh"))
        top = _led(one, None, 76, 91)
        notes += [_note(coda[-1]["start"], ring, x, 0.3, "rh") for x in top]
        notes.append(_note(coda[-1]["start"], ring, low, 0.34, "lh"))
    elif kind == "amen_largo":   # a long «Amen», as «Canto al Padre» ends: the fourth held for measures, the
        # right hand an octave up repeating a short figure over it (its notes, by step to the key's note),
        # then the «primera» rolled from the bass. Soft and wide, the figure fading
        four = (tonic + 5) % 12
        held = coda[-1]["start"] - t0
        iv = {four, (four + q4) % 12, tonic}
        notes += [_note(t0, held, x, 0.4 + (0.06 if i == 0 else 0), "lh")
                  for i, x in enumerate(sorted(_bass_octave(43 + (four - 43) % 12)))]
        mid = _led(iv, prev, 55, 70)
        notes += [_note(t0, held, x, 0.34, "rh") for x in mid]
        # the figure: the IV chord's top three notes in the octave over middle C's octave, up and back,
        # one note an eighth (a quarter in a slow 3/4 or 6/8 still reads as eighths)
        top = sorted(x for x in range(72, 89) if x % 12 in iv)[:3]
        fig = [top[0], top[1], top[2], top[1]]
        step, t, i = 0.5, t0, 0
        while t < coda[-1]["start"] - _EPS:
            notes.append(_note(t, step, fig[i % len(fig)], round(0.42 - 0.14 * (t - t0) / held, 3), "rh"))
            t += step
            i += 1
        prev = mid
        notes += chord(coda[-1]["start"], ring, one, tonic, 0.46, roll=True)
    elif kind == "lejos":   # far away, as «No temas» ends: the bass very deep (two octaves under the staff),
        # the chords very high, I – IV/I – I, each softer, the last one left to ring («dim. al fine»)
        deep = 24 + (tonic - 24) % 12
        low = [deep, deep + 12]
        spans = [(c["start"], c["length"]) for c in coda]
        plan = ([(one, 0.4), ({(tonic + 5) % 12, (tonic + sx) % 12, tonic}, 0.34)] * len(spans))[:len(spans) - 1]
        for (t, d), (pcs, vel) in zip(spans, plan):
            notes += [_note(t, d, x, vel, "rh") for x in _led(pcs, None, 79, 96)]
        notes += [_note(t0, coda[-1]["start"] + ring - t0, x, 0.36, "lh") for x in low]
        last_top = _led(one, None, 79, 96)
        notes += [dict(_note(coda[-1]["start"], ring, x, 0.26, "rh"), roll=i) for i, x in enumerate(last_top)]
    elif kind == "inicio":   # «Como en el principio»: what the introduction played (the first stanza's
        # last phrase), its final chord broken and left to ring, slower (the rit. of the ending)
        end = last if first_end is None else first_end
        first = max(0, end - count + 1)
        while first < end and (measures[first]["silent"] or measures[first].get("intro")):
            first += 1
        # (the last stanza went up: the introduction's music too)
        notes += [dict(n, midi=n["midi"] + shift) for n in _echo(full, measures, first, end - 1, t0)]
        notes += chord(coda[-1]["start"], ring, one, tonic, 0.5, roll=True)
    else:
        n_phrase = count - 1
        first = max(0, last - n_phrase)
        while first < last and (measures[first]["silent"] or measures[first].get("intro")):
            first += 1
        notes += _echo(full, measures, first, last - 1, t0)
        notes += chord(coda[-1]["start"], ring, one, tonic, 0.5, roll=True)
    if colors and notes and kind not in ("fuerte", "apaga", "lejos"):   # the last chord with a ninth on top, as in the arrangements («C(add9)»)
        t_last = max(n["start"] for n in notes)
        last = [n for n in notes if abs(n["start"] - t_last) < _EPS]
        top = max(n["midi"] for n in last if n.get("hand") == "rh")
        nine = top + 1
        while nine % 12 != (tonic + 2) % 12:
            nine += 1
        notes.append(dict(_note(t_last, last[0]["dur"], nine, 0.4, "rh"), roll=max(n.get("roll", 0) for n in last) + 1))
    return notes, coda


ACAPELLA_PHRASES = {"": "No", "primera": "La primera frase del himno", "ultima": "La primera frase de la última estrofa",
                    "final": "La última frase, antes del final"}


def _phrase_ends(data: dict, k0: int, k1: int) -> list[float]:
    """Where the soprano ends a phrase between measures k0 and k1: a note held two beats or more, or followed
    by a rest of a beat (the time its note ends)."""
    ms = data["measures"]
    sop = sorted((n for v in data["voices"] if v["id"] == "soprano" for n in v["notes"]), key=lambda n: n["start"])
    a, z = ms[k0]["start"], ms[k1]["start"] + ms[k1]["length"]
    out = []
    for i, n in enumerate(sop):
        if not a - _EPS <= n["start"] < z - _EPS:
            continue
        beat = beat_q(_measure_at(ms, n["start"])["time"])
        nxt = sop[i + 1]["start"] if i + 1 < len(sop) else float("inf")
        if n["dur"] >= 2 * beat - _EPS or nxt - (n["start"] + n["dur"]) >= beat - _EPS:
            out.append(round(n["start"] + n["dur"], 6))
    return out


def _acapella_phrase(data: dict, ends: list[int], sung, which: str) -> tuple[float, float] | None:
    """The stretch of one phrase the choir sings alone (as the pianists of 9 of 40 arrangements do: the whole
    piano stops for a phrase, 2-10 measures, at the start of the singing, of a later stanza, or at the very
    end). «primera»: the first phrase of stanza 1; «ultima»: the first phrase of the last stanza; «final»:
    the last phrase of the hymn. A phrase is about 4 measures (8 short ones), ending on a held note."""
    ms = data["measures"]
    starts = data.get("stanzas") or [0]
    if which not in ("primera", "ultima", "final") or not ends:
        return None
    i = 0 if which == "primera" else min(len(starts), len(ends)) - 1
    k0, k1 = starts[i], ends[i]
    a0 = ms[k0]["start"]
    first = next((s for s, _e in sung if s >= a0 - _EPS), None)
    if first is None:
        return None
    count = 8 if ms[k1]["length"] <= 2 + _EPS else 4
    cands = _phrase_ends(data, k0, k1)
    if which == "final":
        last = max((e for s, e in sung if s < ms[k1]["start"] + ms[k1]["length"] - _EPS), default=None)
        if last is None:
            return None
        aim = ms[max(k0, k1 - count + 1)]["start"]
        before = [c for c in cands if c < last - 2 * beat_q(ms[k1]["time"]) - _EPS]
        if not before:
            return None
        c = min(before, key=lambda x: abs(x - aim))
        nxt = next((s for s, _e in sung if s >= c - _EPS), None)
        return (nxt, last) if nxt is not None and nxt < last - _EPS else None
    aim = ms[min(k1, k0 + count)]["start"]
    after = [c for c in cands if c > first + 2 * beat_q(ms[k0]["time"]) + _EPS]
    if not after:
        return None
    return first, min(after, key=lambda x: abs(x - aim))


def _silence_parts(piano: list[dict], data: dict, ends: list[int], sung, mute, acapella, phrase: str = "") -> list[dict]:
    """No piano (the lead) where the user asked: measures `mute` [[from, to]] (their numbers), whole stanzas
    `acapella` (from 1: from the choir's first note to the end of the stanza; the way in before it stays,
    so the choir still gets its note) and one phrase `phrase` (ACAPELLA_PHRASES, `_acapella_phrase`)."""
    measures = data["measures"]
    spans = []
    one = _acapella_phrase(data, ends, sung, phrase) if phrase else None
    data["acapella_span"] = list(one) if one else None
    if one:
        spans.append(one)
        for m in measures:
            if one[0] - _EPS <= m["start"] and m["start"] + m["length"] <= one[1] + _EPS:
                m["muted"] = True
    for pair in mute or ():
        try:
            a, b = int(pair[0]), int(pair[1])
        except (TypeError, ValueError, IndexError):
            continue
        a, b = min(a, b), max(a, b)
        for m in measures:
            if isinstance(m.get("number"), int) and a <= m["number"] <= b:
                spans.append((m["start"], m["start"] + m["length"]))
                m["muted"] = True
    starts = data.get("stanzas") or [0]
    for n in acapella or ():
        try:
            i = int(n) - 1
        except (TypeError, ValueError):
            continue
        if not 0 <= i < min(len(starts), len(ends)):
            continue
        a = measures[starts[i]]["start"]
        z = measures[ends[i]]["start"] + measures[ends[i]]["length"]
        first = next((s for s, _e in sung if s >= a - _EPS), a)
        spans.append((first, z))
        for m in measures[starts[i]:ends[i] + 1]:
            m["muted"] = True
    piano = _soft_edges(piano, spans, measures, hold=True)
    for a, z in spans:   # (kept as `quiet`: the other instruments still play from them; only the lead is silent)
        kept = []
        for n in piano:
            if n.get("quiet") or n["start"] + n["dur"] <= a + _EPS or n["start"] >= z - _EPS:
                kept.append(n)
            elif n["start"] < a - _EPS:   # held into it: sounds up to a, the rest goes quiet
                kept += [dict(n, dur=round(a - n["start"], 6)),
                         dict(n, start=round(a, 6), dur=round(n["start"] + n["dur"] - a, 6), quiet=True)]
            else:
                kept.append(dict(n, quiet=True))
        piano = kept
    return piano


def _joined(spans: list[tuple[float, float]]) -> list[tuple[float, float]]:
    """Touching or overlapping stretches as one (a silence of several measures ends once, not at each bar)."""
    out: list[list[float]] = []
    for a, z in sorted(spans):
        if out and a <= out[-1][1] + _EPS:
            out[-1][1] = max(out[-1][1], z)
        else:
            out.append([a, z])
    return [(a, z) for a, z in out]


def _soft_edges(notes: list[dict], spans, measures: list[dict], hold: bool = True) -> list[dict]:
    """Where a part falls silent (`spans`), it does not just stop: it finishes as a player would. The last
    chord before the silence is held (the arpeggio stops on it, at least its last two beats; `hold`, for
    the piano or the organ that leads), the measure before it gets softer (diminuendo), and the notes left
    sounding into the silence stop there. Where the part comes back, its first measure comes in softly."""
    notes = [dict(n) for n in notes]
    for a, z in _joined(spans):
        if z - a < _EPS or not measures:
            continue
        m = _measure_at(measures, max(0.0, a - 0.01))   # (the measure before the silence)
        L, beat = m["length"], beat_q(m["time"])
        live = [n for n in notes if not n.get("quiet")]
        before = sorted((n for n in live if a - L - _EPS <= n["start"] < a - _EPS), key=lambda n: n["start"])
        t0 = max(a - L, a - 2 * beat)
        here = [n for n in before if n["start"] >= t0 - _EPS and not n.get("fill")]   # (a run leads on: not here)
        if hold and here and a - t0 >= beat - _EPS:
            # the last two beats as held chords: one per chord that sounds there (the arpeggio stops)
            groups: list[list[dict]] = []
            for n in here:
                if groups and (n.get("ch") is None or n.get("ch") == groups[-1][0].get("ch")
                               or n["start"] - groups[-1][0]["start"] < beat / 2 - _EPS):
                    groups[-1].append(n)
                else:
                    groups.append([n])
            # what was already sounding at t0 belongs to the first chord (a bass held from the downbeat)
            ringing = [n for n in before if n["start"] < t0 - _EPS < n["start"] + n["dur"] - _EPS
                       and n.get("ch") == groups[0][0].get("ch")]
            groups[0] = ringing + groups[0]
            kept = []
            for n in notes:
                if n.get("quiet") or not (a - L - _EPS <= n["start"] < a - _EPS):
                    kept.append(n)
                elif n["start"] >= t0 - _EPS:
                    continue   # the rest of the arpeggio: held chords instead
                else:
                    kept.append(dict(n, dur=round(min(n["dur"], t0 - n["start"]), 6)) if n["start"] + n["dur"] > t0 + _EPS else n)
            notes = kept
            for gi, grp in enumerate(groups):
                g0 = t0 if gi == 0 else grp[0]["start"]
                g1 = groups[gi + 1][0]["start"] if gi + 1 < len(groups) else a
                lh = sorted({n["midi"] for n in grp if n.get("hand") == "lh"})
                rh = sorted({n["midi"] for n in grp if n.get("hand") != "lh"})
                if not rh and len(lh) > 1:
                    lh, rh = lh[:1], lh[1:]
                vel = round(sum(n["vel"] for n in grp) / len(grp) * 0.9, 3)
                tpl = {k: v for k, v in grp[-1].items() if k not in ("roll", "fill", "mel", "quiet")}
                for i, x in enumerate(lh[:2] + rh[-4:]):
                    notes.append(dict(tpl, start=round(g0, 6), dur=round(g1 - g0, 6), midi=x,
                                      hand="lh" if x in lh[:2] else "rh", vel=round(vel * (1.1 if i == 0 else 1.0), 3),
                                      **({"roll": i} if gi == len(groups) - 1 else {})))
        for n in notes:   # the measure before: softer toward the silence, and nothing rings on into it
            if n.get("quiet"):
                continue
            if a - L - _EPS <= n["start"] < a - _EPS:
                n["vel"] = round(n["vel"] * (1 - 0.3 * (n["start"] - (a - L)) / L), 3)
            if n["start"] < a - _EPS < n["start"] + n["dur"] - _EPS and n["start"] + n["dur"] <= z + _EPS:
                n["dur"] = round(a - n["start"], 6)
        if z < measures[-1]["start"] + measures[-1]["length"] - _EPS:   # coming back: softly, growing over a measure
            Lz = _measure_at(measures, z)["length"]
            for n in notes:
                if not n.get("quiet") and z - _EPS <= n["start"] < z + Lz - _EPS:
                    n["vel"] = round(n["vel"] * (0.72 + 0.28 * (n["start"] - z) / Lz), 3)
    return notes


def _step(level: str, k: int) -> str:
    i = _LEVEL_ORDER.index(level) if level in _LEVEL_ORDER else 3
    return _LEVEL_ORDER[max(0, min(len(_LEVEL_ORDER) - 1, i + k))]


def _plan_levels(plan: str, stanzas: int, ending: str) -> tuple[str, list[str], str]:
    """The loudness of the introduction, of each stanza and of the final, by plan (DYN_PLANS)."""
    n = max(1, stanzas)
    if plan == "auto":   # as the arrangements: the introduction soft, the stanzas growing, the last one strong
        st = ["mf"] if n == 1 else ["mp", "f"] if n == 2 else ["mp"] + ["mf"] * (n - 2) + ["f"]
        fin = "f" if ending in ("fuerte", "grande", "vaiven") else "p" if ending in ("apaga", "alto", "lejos") else "mp"
        return "p", st, fin
    if plan == "suave":   # a prayer
        return "pp", (["p"] * (n - 1) + ["mp"]) if n > 1 else ["p"], "pp"
    if plan == "marcha":   # a march, a hymn of praise
        return "f", (["f"] * (n - 1) + ["ff"]) if n > 1 else ["f"], "ff" if ending in ("fuerte", "grande") else "f"
    return "mf", ["mf"] * n, "mf"


def _dynamics(out: dict, plan: str = "", per_stanza=None, entry: str = "", final: str = "", sections=(),
              ending: str = "amen") -> dict:
    """How loud each part of the track is: the introduction, each stanza (with the interlude after it
    growing or fading toward the next one), the final (a fading one goes down little by little: «dim. al
    fine»; a louder one comes in at once), and the stretches the user set (a level, or growing/fading).
    Every note of the accompaniment (piano and instruments) is scaled; `out["dyn_marks"]` [[q, text]] are
    the marks for the score (pp … ff, cresc., dim.). With nothing chosen, nothing changes."""
    per_stanza = {str(k): v for k, v in (per_stanza or {}).items() if v in LEVELS}
    secs = [x for x in (sections or ()) if x.get("dynamic")]
    out["accomp"].update(dyn=plan if plan in DYN_PLANS else "", dyn_stanzas=per_stanza)
    if not (plan in DYN_PLANS and plan) and not per_stanza and not entry and not final and not secs:
        out["dyn_marks"] = []
        return out
    ms = out["measures"]
    starts = [k for k in (out.get("stanzas") or [0]) if k < len(ms)] or [0]
    e0, levels, f0 = _plan_levels(plan, len(starts), ending)
    entry = entry or e0
    final = final or f0
    levels = [per_stanza.get(str(i + 1), x) for i, x in enumerate(levels)]
    end_all = ms[-1]["start"] + ms[-1]["length"]
    coda = next((m["start"] for m in ms if m.get("coda")), end_all)
    pts: list[tuple[float, float]] = []
    marks: list[list] = []

    def mark(t, text):
        if not marks or marks[-1][1] != text:
            marks.append([round(t, 6), text])

    def ramp(a, z, x, y):   # from level x at a to level y at z (the last measure before a change)
        pts.extend([(a, LEVELS[x]), (z, LEVELS[y])])
        if LEVELS[y] != LEVELS[x]:
            mark(a, "cresc." if LEVELS[y] > LEVELS[x] else "dim.")

    first = ms[starts[0]]["start"]
    if first > _EPS:   # the introduction (and the opening before it)
        pts.append((0.0, LEVELS[entry]))
        mark(0.0, entry)
        last_m = _measure_at(ms, first - 0.01)
        if LEVELS[entry] != LEVELS[levels[0]]:
            ramp(last_m["start"], first, entry, levels[0])
    for i, k in enumerate(starts):
        a = ms[k]["start"]
        z = ms[starts[i + 1]]["start"] if i + 1 < len(starts) else coda
        pts.append((a, LEVELS[levels[i]]))
        mark(a, levels[i])
        if i + 1 < len(starts):   # the interlude after it leads to the next stanza's level
            j = starts[i + 1] - 1
            while j > k and (ms[j].get("silent") or ms[j].get("interlude")) and (ms[j - 1].get("silent") or ms[j - 1].get("interlude")):
                j -= 1
            gap_a = ms[j]["start"] if j > k and (ms[j].get("silent") or ms[j].get("interlude")) else None
            if gap_a is not None and LEVELS[levels[i]] != LEVELS[levels[i + 1]]:
                pts.append((gap_a, LEVELS[levels[i]]))
                ramp(gap_a, z, levels[i], levels[i + 1])
            pts.append((z - _EPS, LEVELS[levels[i + 1]] if gap_a is not None else LEVELS[levels[i]]))
    if coda < end_all - _EPS:
        last = levels[-1]
        if LEVELS[final] < LEVELS[last]:   # fading to the end, the last chord already soft
            last_start = ms[-1]["start"] if ms[-1].get("coda") else coda
            pts.append((coda, LEVELS[last]))
            ramp(coda, max(coda, last_start), last, final)
            pts.append((end_all + 100, LEVELS[final]))
        else:
            pts.extend([(coda - _EPS, LEVELS[last]), (coda, LEVELS[final]), (end_all + 100, LEVELS[final])])
            mark(coda, final)
    pts.sort(key=lambda p: p[0])

    def base(t: float) -> float:
        prev = pts[0]
        for p in pts:
            if p[0] > t + _EPS:
                if p[0] - prev[0] < _EPS:
                    return prev[1]
                return prev[1] + (p[1] - prev[1]) * (t - prev[0]) / (p[0] - prev[0])
            prev = p
        return prev[1]

    spans = []
    for sec in secs:   # stretches set by hand (measure numbers of the hymn, or inside the intro / final)
        span = _section_measures(ms, sec)
        if not span:
            continue
        a, z = min(m["start"] for m in span), max(m["start"] + m["length"] for m in span)
        d = sec["dynamic"]
        if d in LEVELS:
            spans.append((a, z, LEVELS[d], LEVELS[d]))
            mark(a, d)
        else:
            here = min(LEVELS, key=lambda x: abs(LEVELS[x] - base(a)))
            spans.append((a, z, base(a), LEVELS[_step(here, 2 if d == "cresc" else -2)]))
            mark(a, "cresc." if d == "cresc" else "dim.")
        back = min(LEVELS, key=lambda x: abs(LEVELS[x] - base(z)))
        if z < end_all - _EPS:
            marks.append([round(z, 6), back])

    def factor(t: float) -> float:
        for a, z, x, y in spans:
            if a - _EPS <= t < z - _EPS:
                return x + (y - x) * (t - a) / max(_EPS, z - a)
        return base(t)

    for v in out["voices"]:
        if v["id"] != "piano" and not v.get("inst"):
            continue
        for n in v["notes"]:
            f = factor(n["start"])
            if plan == "marcha":   # a march: the first beat of each measure a little stronger
                m = _measure_at(ms, n["start"])
                if abs(n["start"] - m["start"]) < _EPS:
                    f *= 1.08
            n["vel"] = round(max(0.05, min(1.0, n["vel"] * f)), 3)
    out["dyn_marks"] = sorted(marks, key=lambda x: x[0])
    return out


def _falling_bass(data: dict, default_key: int) -> dict:
    """Before everything, the bass falls by half steps from the key's note to its fifth under chords that
    keep that note on top, as «Canto al Padre» and «Nuestro Dios» begin: I – I/7 – I7/♭7 – IV/6 – iv/♭6 –
    I/5 – V7 (in D: D – C♯ – C – B – B♭ – A – A), then the introduction (or the choir) on I. One chord a
    half measure in 4/4 (4 measures), one a measure in shorter ones (7)."""
    ms = data["measures"]
    m0 = ms[0]
    full_len = m0["time"][0] * 4 / m0["time"][1]
    key = m0.get("key", default_key)
    t = tonic_pc(key)
    chords = [   # (bass above the tonic, the chord's notes above the tonic)
        (0, (0, 4, 7)), (11, (0, 4, 7, 11)), (10, (0, 4, 7, 10)), (9, (5, 9, 0)), (8, (5, 8, 0)),
        (7, (0, 4, 7)), (7, (7, 11, 2, 5))]
    each = full_len / 2 if full_len >= 4 - _EPS else full_len
    total = each * len(chords)
    count = int(round(total / full_len + 0.499))
    length = count * full_len
    piano = data["voices"][-1]["notes"]
    _shift_all(data, length)
    start = length - total   # (a whole number of measures: the first one may begin with a rest)
    notes = []
    top = 67 + (t - 67) % 12   # the key's note on top (G4–F♯5), held while the chords change under it
    base = 48 + (t - 48) % 12   # the bass starts on the tonic, C3–B3, and falls
    prev = None
    for i, (b, shape) in enumerate(chords):
        a = start + i * each
        pcs = {(t + x) % 12 for x in shape}
        bass = base - (12 - b) % 12 if b else base
        vel = round(0.32 + 0.12 * i / len(chords), 3)   # it grows into the introduction
        notes += [_note(a, each, bass, vel + 0.05, "lh"), _note(a, each, bass - 12, vel, "lh")] if bass - 12 >= 31 \
            else [_note(a, each, bass, vel + 0.05, "lh")]
        if i == len(chords) - 1:   # V7: its third, seventh and fifth (the top note lets go)
            inner = _voicing(_dominant((t + 7) % 12), top + 1, 3)
        else:
            inner = _inner(pcs - {t}, prev or [], top)
        prev = inner
        notes += [_note(a, each, x, vel, "rh") for x in inner]
    held = _note(start, each * (len(chords) - 1), top, 0.36, "rh")
    for k, n in enumerate(sorted([held] + [n for n in notes if n["start"] < start + _EPS], key=lambda n: n["midi"])):
        n["roll"] = k
    notes.append(held)
    data["voices"][-1]["notes"] = notes + piano
    data["measures"] = [dict(m0, start=round(k * full_len, 6), length=round(full_len, 6), number="inicio",
                             silent=True, intro=True, interlude=False, coda=False, muted=False) for k in range(count)] + ms
    data["stanzas"] = [k + count for k in data.get("stanzas", [])]
    data["accomp"]["intro_measures"] = data["accomp"].get("intro_measures", 0) + count
    return data


def _pedal_opening(data: dict, kind: str, default_key: int) -> dict:
    """Before everything, chords over one note held in the bass, as a songbook introduction does:
    «dominante»: the key's fifth struck on every beat while the chords climb by step over it, the top
    note going up and the sound growing (I/5 – ii/5 – iii/5 – IV/5 – V7sus4 – V7: it leads into the
    key, the choir hears it coming); «tonica»: the key's note held under I – ii/I – ♭VII/I – IV/I –
    iv/I – I (calm and warm: the plagal colours over the tonic). One chord a half measure in 4/4
    (3 measures), one a measure in shorter ones (6)."""
    ms = data["measures"]
    m0 = ms[0]
    full_len = m0["time"][0] * 4 / m0["time"][1]
    beat = beat_q(m0["time"])
    t = tonic_pc(m0.get("key", default_key))
    if kind == "dominante":
        chords = [(0, "M"), (2, "m"), (4, "m"), (5, "M"), (7, "7sus4"), (7, "7")]
        pedal = (t + 7) % 12
    elif kind == "crece":   # pp, held chords over the tonic, «cresc. gradualmente», into the dominant
        chords = [(0, "M"), (5, "M"), (0, "M"), (5, "M"), (0, "M"), (7, "7")]
        pedal = t
    else:
        chords = [(0, "M"), (2, "m"), (10, "M"), (5, "M"), (5, "m"), (0, "M")]
        pedal = t
    each = full_len / 2 if full_len >= 4 - _EPS and kind != "crece" else full_len
    count = int(round(len(chords) * each / full_len + 0.499))
    length = count * full_len
    start = length - len(chords) * each
    piano = data["voices"][-1]["notes"]
    _shift_all(data, length)
    notes = []
    low = 43 + (pedal - 43) % 12   # G2–F♯3
    prev = None
    for i, (off, q) in enumerate(chords):
        a = start + i * each
        root = (t + off) % 12
        if q == "7":
            pcs = list(_dominant(root)[:3])
        elif q == "7sus4":
            pcs = list(_dominant_sus(root)[:3])
        else:
            pcs = [(root + x) % 12 for x in _SHAPE[q]]
        if kind == "dominante":   # the top note climbs: the lowest place above the last chord's top
            vel = round(0.3 + 0.22 * i / (len(chords) - 1), 3)
            ref = max(prev) + 1 if prev else 64
            top = next(x for x in range(ref, ref + 12) if x % 12 in pcs)
            rest = [pc for pc in pcs if pc != top % 12]
            rh = sorted(_voicing(tuple(rest), top, len(rest)) + [top])
        elif kind == "crece":
            vel = round(0.2 + 0.32 * i / (len(chords) - 1), 3)
            rh = _led(set(pcs), prev)
        else:
            vel = round(0.36 + (0.04 if 0 < i < len(chords) - 1 else 0), 3)
            rh = _led(set(pcs), prev)
        prev = rh
        notes += [_note(a, each, x, vel, "rh") for x in rh]
        if kind == "dominante":   # the pedal struck on every beat, the first of each chord stronger
            b = a
            while b < a + each - _EPS:
                d = min(beat, a + each - b)
                notes.append(_note(b, d, low, vel + (0.08 if b == a else 0.02), "lh"))
                if b == a:
                    notes.append(_note(b, d, low - 12, vel, "lh"))
                b += beat
    if kind == "crece":   # the bass held a measure (the fifth under the last chord, the V7); on the other
        # beats the bass's fifth softly, as a pulse that grows with the chords
        for i in range(len(chords)):
            a = start + i * each
            v = round(0.22 + 0.3 * i / (len(chords) - 1), 3)
            b0 = low if chords[i][1] != "7" else 43 + ((t + 7) % 12 - 43) % 12
            notes += [_note(a, each, b0 - 12, v + 0.04, "lh")]
            b = a + beat
            while b < a + each - _EPS:
                notes.append(_note(b, min(beat, a + each - b), b0 + 7 - (12 if b0 + 7 > 55 else 0), v, "lh"))
                b += beat
    if kind == "tonica":   # the tonic held under everything, struck again at each measure
        b = start
        while b < length - _EPS:
            d = min(full_len - (b % full_len) if b % full_len > _EPS else full_len, length - b)
            notes += [_note(b, d, low, 0.42, "lh"), _note(b, d, low - 12, 0.38, "lh")]
            b += d
    first = [n for n in notes if n["start"] < start + _EPS]
    for k, n in enumerate(sorted(first, key=lambda n: n["midi"])):
        n["roll"] = k
    data["voices"][-1]["notes"] = notes + piano
    data["measures"] = [dict(m0, start=round(k * full_len, 6), length=round(full_len, 6), number="inicio",
                             silent=True, intro=True, interlude=False, coda=False, muted=False) for k in range(count)] + ms
    data["stanzas"] = [k + count for k in data.get("stanzas", [])]
    data["accomp"]["intro_measures"] = data["accomp"].get("intro_measures", 0) + count
    return data


INTROS = {"frase": "La última frase de la estrofa", "primera": "La primera frase (termina pidiendo la entrada)",
          "propia": "Propia, con el motivo del himno (como en los arreglos)"}


def _with_intro(data: dict, first_end: int, source: list[dict] | None = None, first_phrase: bool = False) -> dict:
    """The last phrase of the first stanza (4 measures; 8 short ones) played by the piano alone before
    the hymn, its last chord held to the bar. `first_phrase`: the FIRST phrase instead (with the pickup
    measure, if the hymn begins with one): it begins where the hymn begins, not in the middle of a
    stanza, and its end is turned into the way in (II7 → V7) by the caller."""
    ms = data["measures"]
    hold = None
    if first_phrase:
        k0 = (data.get("stanzas") or [0])[0]
        full_len = ms[k0]["time"][0] * 4 / ms[k0]["time"][1]
        count = 8 if full_len <= 2 + _EPS else 4
        first = k0
        sung0 = min((n["start"] for v in data["voices"] if v["id"] in VOICES for n in v["notes"]), default=ms[k0]["start"])
        # a pickup: a short first measure, or a whole one written with rests before the first note
        pickup = ms[k0]["length"] < full_len - _EPS or sung0 - ms[k0]["start"] >= ms[k0]["length"] / 2 - _EPS
        # where the phrase really ends: a held note (two beats or more, or a rest of a beat after it) in the
        # measure nearest to the fourth full one; from there the piano holds its chord (the next phrase's
        # pickup, sung in the same measure, is not played: it would be left hanging)
        target = k0 + count - 1 + (1 if pickup else 0)
        beat = beat_q(ms[k0]["time"])
        sop = sorted((n for v in data["voices"] if v["id"] == "soprano" for n in v["notes"]), key=lambda n: n["start"])
        cands = []
        for k in range(k0 + (2 if pickup else 1), min(first_end, k0 + 2 * count) + 1):
            m = ms[k]
            for i, n in enumerate(sop):
                if not m["start"] - _EPS <= n["start"] < m["start"] + m["length"] - _EPS:
                    continue
                nxt = sop[i + 1]["start"] if i + 1 < len(sop) else float("inf")
                if n["dur"] >= 2 * beat - _EPS or nxt - (n["start"] + n["dur"]) >= beat - _EPS:
                    cands.append((abs(k - target), -k, k, n["start"]))
        hold = None
        if cands:
            _d, _k, last, hold = min(cands)
        else:
            last = min(first_end, target)
        a, z = ms[first]["start"], ms[last]["start"] + ms[last]["length"]
        first_end = last
    else:
        count = 8 if ms[first_end]["length"] <= 2 + _EPS else 4
        first = max(0, first_end - count + 1)
        a, z = ms[first]["start"], ms[first_end]["start"] + ms[first_end]["length"]
    length = z - a
    piano = data["voices"][-1]["notes"]
    intro_notes = []
    for n in (source if source is not None else piano):
        if a - _EPS <= n["start"] < z - _EPS:
            x = dict(n)
            x["start"] = round(n["start"] - a, 6)
            x["dur"] = round(min(n["dur"], z - n["start"]), 6)
            intro_notes.append(x)
    if first_phrase and hold is not None:   # the phrase's last chord held to the bar, nothing after it but
        # the left hand still moving on that chord (it does not freeze: the way in follows with the same motion)
        h = round(hold - a, 6)
        at_h = [x for x in intro_notes if x["start"] <= h + _EPS < x["start"] + x["dur"] + _EPS]
        held_ch = next((x.get("ch") for x in at_h if x.get("ch")), None)
        kept, moving = [], []
        for x in intro_notes:
            if x["start"] > h + _EPS:
                if x.get("hand") == "lh" and held_ch is not None and x.get("ch") == held_ch:
                    moving.append(x)   # (its broken chord goes on)
                continue
            if x["start"] + x["dur"] > h + _EPS and (x.get("hand") != "lh" or x["dur"] > 1 + _EPS):
                x["dur"] = round(length - x["start"], 6)
            kept.append(x)
        lh = sorted({x["midi"] for x in intro_notes if x.get("hand") == "lh" and x.get("ch") == held_ch
                     and x["dur"] <= 1 + _EPS}) if held_ch is not None else []
        t = max([h] + [x["start"] + x["dur"] for x in moving + [x for x in kept if x.get("hand") == "lh"
                                                                   and x["dur"] <= 1 + _EPS]])
        if len(lh) >= 2:
            cycle = lh + lh[-2:0:-1]
            k = 0
            while t < length - _EPS:
                moving.append(dict(_note(t, min(0.5, length - t), cycle[k % len(cycle)], 0.38, "lh"), ch=held_ch))
                t += 0.5
                k += 1
        intro_notes = kept + moving
    intro_ms = []
    for k in range(first, first_end + 1):
        m = dict(ms[k])
        m["start"] = round(m["start"] - a, 6)
        m["number"] = "intro"
        m["intro"] = True
        m["muted"] = False   # (a copy of the hymn's measures: the piano plays here, whatever is silent there)
        intro_ms.append(m)
    _shift_all(data, length)
    data["voices"][-1]["notes"] = intro_notes + piano
    data["measures"] = intro_ms + ms
    data["stanzas"] = [k + len(intro_ms) for k in data.get("stanzas", [])]
    data["accomp"]["intro_measures"] = len(intro_ms)
    return data


def _own_intro(data: dict, variant: int, sus: bool, default_key: int) -> dict:
    """An introduction of its own, as the arrangements begin (none of them plays a cut-off stanza): four
    measures (eight short ones), soft, on a plan of chords of their own (variant 1: I – vi – IV – V, as
    «Gloria a Dios»; 2: the bass falling by step, I – V/7 – vi – I/5 – IV – I/3 – ii – V, as «Jehová está
    en su santo templo»; 3: over the key's note, I – IV/I – vi/I – V), the hymn's opening motive on top,
    said again over the next chords (moved by step in the scale where that fits them better) and broken
    off the third time, then the dominant suspended and resolved, held and softer: the choir hears its
    tune and its key, and the piano asks it to come in. The left hand plays calm: the bass at each
    figure and the chord's fifth, one note at a time."""
    ms = data["measures"]
    k0 = (data.get("stanzas") or [0])[0]
    full_len = ms[k0]["time"][0] * 4 / ms[k0]["time"][1]
    m_full = next((m for m in ms[k0:] if m["length"] >= full_len - _EPS), ms[k0])
    beat = beat_q(m_full["time"])
    key = ms[k0].get("key", default_key)
    t = _home(key)
    L = full_len
    bars = 8 if L <= 2 + _EPS else 4
    total = bars * L
    sop = sorted((n for v in data["voices"] if v["id"] == "soprano" for n in v["notes"]), key=lambda n: n["start"])
    if not sop:
        return data
    # the motive: from the first downbeat sung, one measure (two if that is a single long note)
    down = next((m["start"] for m in ms[k0:] if m["start"] >= sop[0]["start"] - _EPS), sop[0]["start"])
    span = L if len([n for n in sop if down - _EPS <= n["start"] < down + L - _EPS]) > 1 else 2 * L
    motive = [(round(n["start"] - down, 6), min(n["dur"], down + span - n["start"]), n["midi"])
              for n in sop if down - _EPS <= n["start"] < down + span - _EPS]
    if not motive:
        return data
    plans = {1: [(0, "M", 0), (9, "m", 9), (5, "M", 5), (7, "V", 7)],
             2: [(0, "M", 0), (7, "M", 11), (9, "m", 9), (0, "M", 7), (5, "M", 5), (0, "M", 4), (2, "m7", 2), (7, "V", 7)],
             3: [(0, "M", 0), (5, "M", 0), (9, "m", 0), (7, "V", 7)]}
    if _MINOR.get():   # in a minor key: i – ♭VI – iv – V; the bass falling from the tonic as «Upper Room» begins
        # (i – i/♭7 – ♭VI – V – iv – i/3 – iiø – V); over the tonic, i – iv/i – ♭VI/i – V
        plans = {1: [(0, "m", 0), (8, "M", 8), (5, "m", 5), (7, "V", 7)],
                 2: [(0, "m", 0), (0, "m", 10), (8, "M", 8), (7, "M", 7), (5, "m", 5), (0, "m", 3), (2, "m7b5", 2), (7, "V", 7)],
                 3: [(0, "m", 0), (5, "m", 0), (8, "M", 0), (7, "V", 7)]}
    plan = plans.get(variant, plans[1])
    each = total / len(plan)
    segs = []
    for i, (root, q, bass) in enumerate(plan):
        a = i * each
        n_before = len(segs)
        if q == "V":   # the dominant: suspended first (half of it) when asked, then the seventh
            if sus and each >= 2 * beat - _EPS:
                half = max(beat, round(each / 2 / beat) * beat)
                segs.append(dict(_seg(a, a + half, t + 7, "7sus4"), cad=True))
                segs.append(dict(_seg(a + half, a + each, t + 7, "7"), cad=True))
            else:
                segs.append(dict(_seg(a, a + each, t + 7, "7"), cad=True))
        else:
            segs.append(_seg(a, a + each, t + root, q))
        for sg in segs[n_before:]:
            sg["bass_pc"] = (t + bass) % 12
    cad = min(s["start"] for s in segs if s.get("cad"))
    scale = [x for x in range(36, 100) if (x - t) % 12 in _home_scale()]

    def seg_at(x):
        return next((s for s in segs if s["start"] - _EPS <= x < s["end"] - _EPS), segs[-1])

    def moved(notes, steps):   # by `steps` degrees of the scale (a note off the scale moves by semitones)
        out = []
        for st, d, m in notes:
            if m in scale:
                out.append((st, d, scale[scale.index(m) + steps]))
            else:
                out.append((st, d, m + (2 * steps)))
        return out

    def clash(notes, at):   # how much of it rubs against the chords under it (half a step from a chord tone)
        bad = 0.0
        for st, d, m in notes:
            pcs = chord_tones(seg_at(at + st))
            if m % 12 not in pcs and any((m - c) % 12 in (1, 11) for c in pcs):
                bad += d * (2 if abs((at + st) % beat) < _EPS else 1)
        return bad

    lift = 0   # the motive sung where it sounds best above the left hand
    while min(m for _s, _d, m in motive) + lift < 64:
        lift += 12
    while max(m for _s, _d, m in motive) + lift > 86:
        lift -= 12
    base = [(st, d, m + lift) for st, d, m in motive if st >= 0]   # (the hymn's pickup is left to the choir)
    starts = sorted({0.0, round(bars // 4 * L, 6), round(bars // 2 * L, 6)})
    melody = []
    for j, at in enumerate(starts):
        nxt = starts[j + 1] if j + 1 < len(starts) else cad
        cand = [moved(base, k) for k in (0, 1, -1, 2, -2)]
        notes = min(cand, key=lambda ns: clash(ns, at))
        if j == len(starts) - 1:   # the third time broken off: its first half, the last note held
            notes = [x for x in notes if x[0] < span / 2 - _EPS] or notes[:1]
        notes = [(at + st, min(d, nxt - at - st), m) for st, d, m in notes if at + st < nxt - _EPS]
        if notes and j == len(starts) - 1:
            st, d, m = notes[-1]
            notes[-1] = (st, nxt - st, m)
        melody += notes
    # over the dominant: a note of it near the choir's first note, held (the question the choir answers)
    first_sung = sop[0]["midi"]
    ref = melody[-1][2] if melody else 72
    while first_sung < ref - 6:   # (in the tune's register, above the chords)
        first_sung += 12
    while first_sung > ref + 6:
        first_sung -= 12
    v_pcs = {(t + 7) % 12, (t + 11) % 12, (t + 2) % 12, (t + 5) % 12}
    held = min((x for x in range(first_sung - 5, first_sung + 6) if x % 12 in v_pcs and x != first_sung),
               key=lambda x: (abs(x - first_sung), x))
    melody.append((cad, total - cad, held))
    bar_list = [dict(m_full, start=round(k * L, 6), length=round(L, 6)) for k in range(bars)]
    out = []
    for st, d, m in melody:
        grow = 0.78 + 0.22 * min(1.0, st / max(cad, 1e-6))
        vel = round((0.62 if st < cad else 0.5) * grow, 3)
        out.append(dict(_note(st, max(0.05, d), m, vel, "rh"), mel=True))
    prev = None
    for sg in segs:   # the right hand under the tune: the chord held, voice-led, below it
        top = min([m for st, d, m in melody if st < sg["end"] - _EPS and st + d > sg["start"] + _EPS] or [76])
        rh = _led(chord_tones(sg), prev, 52, max(56, top - 2))
        prev = rh
        g = 0.78 + 0.22 * min(1.0, sg["start"] / max(cad, 1e-6))
        vel = round((0.34 if not sg.get("cad") else 0.3) * g, 3)
        out += [_note(sg["start"], sg["end"] - sg["start"], x, vel, "rh") for x in rh]
        # the left hand, calm as the pianists of the arrangements play it alone (0.65 notes a beat, not
        # eighths): the bass at each figure (half a 4/4 measure, a 3/4 measure, a dotted beat), then the
        # chord's fifth, one note at a time; the first chord with its octave below
        b = 36 + (sg["bass_pc"] - 36) % 12
        if b < 40:
            b += 12
        fifth = (sg["root"] + 7) % 12
        alt = next((x for x in range(b - 1, 35, -1) if x % 12 == fifth), None) \
            or next((x for x in range(b + 1, b + 12) if x % 12 == fifth), None)
        if sg.get("bass_pc") != sg["root"] % 12:   # an inversion keeps its bass (the line it walks)
            alt = None
        lh = []
        for k, (x, d, _first) in enumerate(_pieces(sg, bar_list)):
            n = b if k % 2 == 0 or alt is None else alt
            lh.append(_note(x, d, n, round((0.5 if k == 0 else 0.4) * g, 3), "lh"))
            if sg is segs[0] and k == 0 and n - 12 >= 33:
                out.append(_note(x, d, n - 12, round(0.42 * g, 3), "lh"))
        # into the next chord: on the last beat, a note of the scale a step from its bass (the pianists
        # play 0.62 notes a beat alone, a little more than a bass at each half measure)
        nxt = segs[segs.index(sg) + 1] if sg is not segs[-1] else None
        if nxt is not None and not sg.get("cad") and lh and lh[-1]["dur"] >= 2 * beat - _EPS:
            nb = 36 + (nxt["bass_pc"] - 36) % 12
            if nb < 40:
                nb += 12
            here = lh[-1]["midi"]
            side = [y for y in (nb - 2, nb - 1, nb + 1, nb + 2) if y in scale and y != here]
            if side and abs(nb - here) > 2:
                lead = min(side, key=lambda y: (abs(y - here), y))
                lh[-1]["dur"] = round(lh[-1]["dur"] - beat, 6)
                lh.append(_note(sg["end"] - beat, beat, lead, round(0.36 * g, 3), "lh"))
        out += lh
    for n in out:
        n["ch"] = sorted(chord_tones(seg_at(n["start"])))
    piano = data["voices"][-1]["notes"]
    _shift_all(data, total)
    data["voices"][-1]["notes"] = out + piano
    data["measures"] = [dict(m_full, start=round(k * L, 6), length=round(L, 6), number="intro", intro=True, muted=False,
                             silent=False, interlude=False, coda=False) for k in range(bars)] + ms
    data["stanzas"] = [k + bars for k in data.get("stanzas", [])]
    data["accomp"]["intro_measures"] = bars
    return data


# ---------------------------------------------------------------- saving the track
def _vlq(n: int) -> bytes:
    n = max(0, n)
    out = [n & 0x7F]
    n >>= 7
    while n:
        out.append(0x80 | (n & 0x7F))
        n >>= 7
    return bytes(reversed(out))


def to_midi(data: dict, voices: dict[str, float], tempo: float, semitones: int = 0) -> bytes:
    """A standard MIDI file: one track per voice asked for ({id: volume 0…1}), piano sound, with the
    speed of the player (quarter notes per minute) and the loudness of each note."""
    tpq = 480
    beat = beat_q(data["measures"][0]["time"]) if data["measures"] else 1.0
    us = int(60_000_000 / (float(tempo) * beat)) if tempo else 500_000   # tempo: beats a minute
    m0 = data["measures"][0] if data["measures"] else {"time": [4, 4]}
    num, den = m0["time"]
    head = (b"\x00\xff\x51\x03" + us.to_bytes(3, "big")
            + b"\x00\xff\x58\x04" + bytes([num, max(0, den.bit_length() - 1), 24, 8]))
    changes: dict[int, int] = {}   # the rit.: a tempo change every eighth note, then «a tempo»
    rits = data.get("rit") or ()
    stop = (data["measures"][-1]["start"] + data["measures"][-1]["length"]) + 8 if data["measures"] else 0
    for a, z, _f0, _f1 in rits:
        q = a
        while q < min(z, stop) - _EPS:
            changes[round(q * tpq)] = int(us / _speed(rits, q))
            q += 0.5
        if not any(abs(b - z) < _EPS for b, *_ in rits):
            changes.setdefault(round(z * tpq), int(us / _speed(rits, z)))
    last = 0
    for at in sorted(changes):   # in order: the stretches may overlap or come unsorted
        head += _vlq(at - last) + b"\xff\x51\x03" + min(changes[at], 0xFFFFFF).to_bytes(3, "big")
        last = at
    tracks = [head + b"\x00\xff\x2f\x00"]
    chosen = [v for v in data["voices"] if voices.get(v["id"], 0) > 0]
    program = {"organ": 19, "strings": 48, "flute": 73, "oboe": 68, "clarinet": 71, "bassoon": 70, "horn": 60,
               "trumpet": 56, "trombone": 57, "tuba": 58, "harp": 46, "timpani": 47,
               "guitar": 24}   # General MIDI (24 = nylon guitar)
    for i, v in enumerate(chosen[:15]):
        ch = i if i < 9 else i + 1   # (channel 10 is for drums)
        vol = max(0.0, min(1.0, voices[v["id"]]))
        evs = []
        for n in v["notes"]:
            x = n["midi"] + semitones
            if not 0 <= x <= 127:
                continue
            vel = max(1, min(127, round(110 * n.get("vel", 0.8) * vol)))
            spread = n.get("roll", 0) * tpq // 20   # a chord broken upwards
            on, off = round(n["start"] * tpq) + spread, round((n["start"] + n["dur"]) * tpq)
            evs.append((off, 0, bytes([0x80 | ch, x, 0])))
            evs.append((on, 1, bytes([0x90 | ch, x, vel])))
        evs.sort(key=lambda e: (e[0], e[1]))
        name = v["name"].encode("utf-8")[:120]
        body = b"\x00\xff\x03" + _vlq(len(name)) + name + bytes([0, 0xC0 | ch, program.get(v.get("inst"), 0)])
        t = 0
        for at, _k, msg in evs:
            body += _vlq(at - t) + msg
            t = at
        body += b"\x00\xff\x2f\x00"
        tracks.append(body)
    out = b"MThd" + (6).to_bytes(4, "big") + (1).to_bytes(2, "big") + len(tracks).to_bytes(2, "big") \
        + tpq.to_bytes(2, "big")
    for tr in tracks:
        out += b"MTrk" + len(tr).to_bytes(4, "big") + tr
    return out


def _spelled(midi: int, fifths: int):
    """The note's name as the key would write it: black keys as flats in flat keys (D♭, not C♯),
    as sharps in sharp keys; in C, the usual F♯ C♯ G♯ but B♭ and E♭."""
    from music21 import pitch

    p = pitch.Pitch(midi=midi)   # music21: C♯ E♭ F♯ G♯ B♭
    in_key = _key_names(fifths).get(midi % 12)
    if in_key:   # a note of the scale: as the key writes it (D♯ in B major, C♭ in G♭ major)
        out = pitch.Pitch(f"{in_key}4")
        while out.midi < midi:
            out.octave += 1
        while out.midi > midi:
            out.octave -= 1
        return out
    if p.accidental is not None and p.accidental.alter != 0:
        if fifths > 0 and p.accidental.alter < 0:
            p = p.getLowerEnharmonic()    # E♭ → D♯ in sharp keys
        elif fifths < 0 and p.accidental.alter > 0:
            p = p.getHigherEnharmonic()   # C♯ → D♭ in flat keys
        elif fifths == 0 and p.name in ("A#", "D#"):
            p = p.getHigherEnharmonic()
    return p


def _key_names(fifths: int) -> dict[int, str]:
    """Pitch class → name of the major scale with that signature (C, D, E, F♯… in G)."""
    from music21 import key

    return {x.pitchClass: x.name for x in key.KeySignature(fifths).asKey("major").getPitches()}


def _layers(notes: list[dict]) -> list[list[tuple]]:
    """A hand's notes as layers (voices of the staff): notes that start and end together form a chord,
    and each chord goes to the first layer that is free by then (a held bass and the broken chord
    above it end up in two layers, without ties everywhere)."""
    from fractions import Fraction

    groups: dict[tuple, list[int]] = {}
    slurred: set[tuple] = set()   # chords under a slur, after its first note (a melisma of the choir)
    for n in notes:
        s = Fraction(n["start"]).limit_denominator(48)
        e = s + Fraction(n["dur"]).limit_denominator(48)
        groups.setdefault((s, e), []).append(n["midi"])
        if n.get("slur"):
            slurred.add((s, e))
    layers: list[list[tuple]] = []
    for (s, e), ps in sorted(groups.items(), key=lambda g: (g[0][0], -(g[0][1] - g[0][0]))):
        item = (s, e, sorted(set(ps)), (s, e) in slurred)
        for lay in layers:
            if lay[-1][1] <= s:
                lay.append(item)
                break
        else:
            layers.append([item])
    return layers


CHOIR_LAYOUTS = ("4", "2")   # the choir over the track: a staff per voice, or two staves as in the hymnal


def to_score(data: dict, title: str, semitones: int = 0, choir: bool = False, layout_: str = "4"):
    """The piano part as a score of two staves (right hand / left hand), measure by measure as it
    sounds, in the key it is played in. With `choir`, the voices and their words above it, so the
    singers see where they come in: a staff per voice (`layout_` "4"), or as in the hymnal ("2":
    soprano and alto together in treble clef, baritone and bass together in bass clef), with the
    slurs of their melismas."""
    from music21 import clef, layout, metadata, note, stream

    piano = next(v for v in data["voices"] if v["id"] == "piano")
    def hand(n):
        return n.get("hand") or ("rh" if n["midi"] >= 60 else "lh")
    score = stream.Score()
    score.metadata = metadata.Metadata(title=title)
    alone = piano.get("inst") != "organ" and not any(v.get("inst") and v["id"] != "piano" for v in data["voices"])
    score.metadata.composer = "Pista de piano (Coralis)" if alone else "Pista (Coralis)"
    staves = []
    if choir:
        sing = {v["id"]: v for v in data["voices"] if v["id"] in VOICES and v["notes"]}

        def upper_clef(notes):
            mids = sorted(n["midi"] for n in notes)
            return clef.Treble8vbClef() if mids[len(mids) // 2] + semitones < 60 else clef.TrebleClef()

        if layout_ == "2" and sing:
            for pair, c_of in ((("soprano", "alto"), upper_clef), (("tenor", "bass"), lambda ns: clef.BassClef())):
                vs = [sing[x] for x in pair if x in sing]
                if not vs:
                    continue
                ps = stream.Part(id="".join(x[0] for x in pair))
                ps.partName = " y ".join(v["name"] for v in vs)
                lays, stems, word_layers = [], [], set()
                for i, v in enumerate(vs):
                    own = _layers(v["notes"])
                    if i == 0:
                        word_layers |= set(range(len(lays), len(lays) + len(own)))
                    lays += own
                    stems += [("up" if i == 0 else "down") if len(vs) > 1 else None] * len(own)
                # the words between the staves, on the upper voice; below the lower staff only when the
                # men sing other words than the women (a reply of their own)
                words = vs[0].get("words") or []
                if pair[0] == "tenor" and "soprano" in sing and _same_words(words, sing["soprano"].get("words") or []):
                    words = []
                staves.append((ps, lays, c_of([n for v in vs for n in v["notes"]]), words,
                               {"stems": stems, "word_layers": word_layers}))
        else:
            for v in sing.values():
                c = upper_clef(v["notes"]) if v["id"] in ("soprano", "alto") else clef.BassClef()
                ps = stream.Part(id=v["id"])
                ps.partName = v["name"]
                staves.append((ps, _layers(v["notes"]), c, v.get("words") or [], {}))
    sung = len(staves)
    groups = []
    # the instruments that join the track, above the piano (or organ)
    extra = {v["id"]: v for v in data["voices"] if v.get("inst") and v["id"] != "piano" and v["notes"]}
    if "flute" in extra:
        ps = stream.Part(id="flute"); ps.partName = "Flauta"
        staves.append((ps, _layers(extra["flute"]["notes"]), clef.TrebleClef(), [], {}))
    for x in ("oboe", "clarinet", "bassoon", "horn", "trumpet", "trombone", "tuba", "timpani"):
        if x in extra:
            ps = stream.Part(id=x); ps.partName = extra[x]["name"]
            mids = sorted(n["midi"] for n in extra[x]["notes"])
            staves.append((ps, _layers(extra[x]["notes"]), clef.TrebleClef() if mids[len(mids) // 2] >= 57 else clef.BassClef(), [], {}))
    if "harp" in extra:
        up, down = stream.PartStaff(id="harp_up"), stream.PartStaff(id="harp_down")
        up.partName = down.partName = "Arpa"
        ns = extra["harp"]["notes"]
        staves.append((up, _layers([n for n in ns if n["midi"] >= 60]), clef.TrebleClef(), [], {}))
        staves.append((down, _layers([n for n in ns if n["midi"] < 60]), clef.BassClef(), [], {}))
        groups.append(layout.StaffGroup([up, down], name="Arpa", symbol="brace"))
    if "strings" in extra:
        up, down = stream.PartStaff(id="str_up"), stream.PartStaff(id="str_down")
        up.partName = down.partName = "Cuerdas"
        ns = extra["strings"]["notes"]
        staves.append((up, _layers([n for n in ns if hand(n) == "rh"]), clef.TrebleClef(), [], {}))
        staves.append((down, _layers([n for n in ns if hand(n) == "lh"]), clef.BassClef(), [], {}))
        groups.append(layout.StaffGroup([up, down], name="Cuerdas", symbol="brace"))
    if "organ" in extra:
        ps = stream.Part(id="organ_pad"); ps.partName = "Órgano"
        ns = extra["organ"]["notes"]
        mids = sorted(n["midi"] for n in ns)
        staves.append((ps, _layers(ns), clef.TrebleClef() if mids[len(mids) // 2] >= 60 else clef.BassClef(), [], {}))
    rh, lh = stream.PartStaff(id="rh"), stream.PartStaff(id="lh")
    lead = "Órgano" if piano.get("inst") == "organ" else "Piano"
    rh.partName = lh.partName = lead
    staves.append((rh, _layers([n for n in piano["notes"] if hand(n) == "rh"]), clef.TrebleClef(), [], {}))
    staves.append((lh, _layers([n for n in piano["notes"] if hand(n) == "lh"]), clef.BassClef(), [], {}))
    for ps, lays, c, words, meta in staves:
        _write_staff(ps, lays, data, semitones, c, words, **meta)
        # the short name, on every system after the first (as printed scores do: «Fl.», «Pno.»)
        from .model.export import short_name
        ps.partAbbreviation = short_name(ps.partName or "")
        score.insert(0, ps)
    from music21 import expressions
    top = staves[0][0].getElementsByClass("Measure")
    marks = [(a, "rit.") for a, z, f0, f1 in data.get("rit") or () if f1 < f0]
    marks += [(a, "Más movimiento") for a, z, f0, f1 in data.get("rit") or () if f0 == f1 > 1]
    marks += [(a, "Más ancho") for a, z, f0, f1 in data.get("rit") or () if f0 == f1 == BROAD]
    marks += [(z, "a tempo") for a, z, f0, f1 in data.get("rit") or ()
              if f1 < f0 and not any(abs(b - z) < _EPS for b, *_ in data["rit"])]
    for q, text in marks:
        k = _index_at(data["measures"], q)
        if k < len(top):
            top[k].insert(round(q - data["measures"][k]["start"], 6), expressions.TextExpression(text))
    from music21 import dynamics as m21dyn
    for q, text in data.get("dyn_marks") or ():   # pp … ff, cresc., dim.
        k = _index_at(data["measures"], q)
        if k < len(top):
            at = round(q - data["measures"][k]["start"], 6)
            top[k].insert(at, m21dyn.Dynamic(text) if text in LEVELS else expressions.TextExpression(text))
    score.insert(0, layout.StaffGroup([rh, lh], name=lead, symbol="brace"))
    for gr in groups:
        score.insert(0, gr)
    if choir and sung > 1:
        score.insert(0, layout.StaffGroup([s[0] for s in staves[:sung]], symbol="bracket"))
    return score


def _same_words(a: list[dict], b: list[dict]) -> bool:
    """The same words at the same moments (the men singing with the women)."""
    def key_(ws):
        return [(round(w["start"], 3), (w.get("text") or "").strip().lower()) for w in ws if w.get("text")]
    return key_(a) == key_(b)


def _write_staff(ps, lays: list[list[tuple]], data: dict, semitones: int, first_clef, words: list[dict],
                 stems: list | None = None, word_layers: set | None = None) -> None:
    """One staff, measure by measure along the track: notes cut at the barlines with ties, the
    words on the notes they start with (only on the layers in `word_layers`, if given), the slurs of
    the melismas, and each layer's stems (`stems`: "up", "down" or None) when two voices share it."""
    from fractions import Fraction

    from music21 import chord, key, meter, note, spanner, stream, tie
    from music21.stream.enums import ShowNumber

    from .model.transpose import key_after

    at = {Fraction(w["start"]).limit_denominator(48): w for w in words}
    last_time, last_key, last_num = None, None, None
    prev_el: dict[int, object] = {}       # layer → its last note or chord written (a slur starts there)
    slurs: dict[int, list] = {}           # layer → the notes of the slur being drawn

    def close(li):
        if len(slurs.get(li) or ()) >= 2:
            ps.insert(0, spanner.Slur(slurs[li]))
        slurs[li] = []
    total = len(data["measures"])
    for k, m in enumerate(data["measures"]):
        a = Fraction(m["start"]).limit_denominator(48)
        z = a + Fraction(m["length"]).limit_denominator(48)
        base = m.get("key", data.get("key", 0))
        fifths = key_after(base, semitones) if semitones else base
        # the hymn's own measure numbers (the ones the player and the track tools use); the measures the
        # track adds (introduction, longer interludes, ending) carry none
        num = m.get("number")
        own = isinstance(num, int) and num != last_num
        meas = stream.Measure(number=num if own else (last_num or 0))
        if own:
            last_num = num
        else:
            meas.numberSuffix = "x"
            meas.showNumber = ShowNumber.NEVER
        if k == 0:
            meas.insert(0, first_clef)
        if tuple(m["time"]) != last_time:
            meas.insert(0, meter.TimeSignature(f"{m['time'][0]}/{m['time'][1]}"))
        if fifths != last_key:
            meas.insert(0, key.KeySignature(fifths))
        used = [(oi, lay) for oi, lay in enumerate(lays) if any(e > a and s < z for s, e, *_ in lay)] or [(0, [])]
        for li, (oi, lay) in enumerate(used):
            voice = stream.Voice(id=str((oi if stems else li) + 1))
            stem = stems[oi] if stems and oi < len(stems) else None
            t = a
            for s, e, ps_, slur in lay:
                if e <= a or s >= z:
                    continue
                s2, e2 = max(s, a), min(e, z)
                if s2 > t:
                    r = note.Rest(quarterLength=float(s2 - t))
                    if li if not stems else stem == "down":
                        r.style.hideObjectOnPrint = True
                    voice.append(r)
                    close(oi)              # a rest ends the melisma
                    prev_el.pop(oi, None)
                heads = [note.Note(_spelled(x + semitones, fifths)) for x in ps_]
                el = chord.Chord(heads) if len(heads) > 1 else heads[0]
                el.quarterLength = float(e2 - s2)
                if stem:
                    el.stemDirection = stem
                more = e > z and k < total - 1   # the last chord rings on: no tie to nowhere
                if s < a or more:
                    el.tie = tie.Tie("continue" if s < a and more else "stop" if s < a else "start")
                if s >= a:   # (the rest of a note held over the barline neither starts nor ends a slur)
                    if slur and oi in prev_el:
                        if not slurs.get(oi):
                            slurs[oi] = [prev_el[oi]]
                        slurs[oi].append(el)
                    elif not slur:
                        close(oi)
                    prev_el[oi] = el
                w = at.get(s) if s >= a and (word_layers is None or oi in word_layers) else None
                if w and w.get("text"):
                    ly = note.Lyric(text=w["text"], number=1)
                    ly.syllabic = w.get("syl") or "single"
                    el.lyrics.append(ly)
                voice.append(el)
                t = e2
            if t < z:
                r = note.Rest(quarterLength=float(z - t))
                if li if not stems else stem == "down":
                    r.style.hideObjectOnPrint = True
                voice.append(r)
                close(oi)
                prev_el.pop(oi, None)
            if len(used) == 1:
                for el in voice.elements:
                    meas.append(el)
            else:
                meas.insert(0, voice)
        if k == total - 1:
            meas.rightBarline = "final"
        ps.append(meas)
        last_time, last_key = tuple(m["time"]), fifths
    for li in list(slurs):
        close(li)


# ---------------------------------------------------------------- the recommended way, hymn by hymn
# words that tell what a hymn is about (stems: a word counts when it begins with one; the short ones are whole
# words). Left out on purpose: «dolor», «noche», «muerte», «cerca» — the hymns of heaven say «no más dolor»
_PRAISE = ("alab", "gloria", "glorios", "aleluya", "hosanna", "cantad", "cantemos", "victori", "triunf", "gozo",
           "gozos", "alegr", "exalt", "majest", "celebr", "adelante", "firmes", "soldado", "batalla", "trompeta",
           "coron", "honra", "magnific", "jubil", "vencer", "vencedor", "marcha", "grandioso", "engrandec", "poderos")
_PRAISE_WORDS = ("rey", "rey,", "reyes", "fuerte", "poder")
_PRAYER = ("oracion", "orar", "cruz", "calvario", "sangre", "perdon", "consagr", "rindo", "rendir", "humild",
           "mansedumbre", "reposo", "quietud", "consuel", "tierno", "arrepent", "herid", "cordero", "ofrenda",
           "guiame", "suplic", "plegaria", "lagrima", "llanto", "postr", "entrego", "entrega", "quedate", "rodilla",
           "duerm", "nana", "arrull", "silencio", "contrit", "quebrant")
_PRAYER_WORDS = ("ora", "oro", "paz", "calma", "cena")


def _count_words(text: str, stems, whole) -> int:
    import re
    toks = re.findall(r"[a-zñ]+", text)
    return sum(1 for t in toks if t in whole or any(t.startswith(k) for k in stems))


def _plain(text: str) -> str:
    import unicodedata
    return "".join(c for c in unicodedata.normalize("NFD", text.lower()) if unicodedata.category(c) != "Mn")


def _lyric_text(data: dict) -> str:
    """The words of the voice with the most lyrics, joined into words."""
    best = max((v for v in data["voices"] if v["id"] in VOICES), key=lambda v: len(v.get("words") or []), default=None)
    out = []
    for w in (best or {}).get("words") or []:
        out.append(w.get("text", "") + ("" if w.get("syl") in ("begin", "middle") else " "))
    return _plain("".join(out))


def recommend(data: dict) -> dict:
    """The track settings that suit THIS hymn, chosen by rules (never at random: the same hymn always gets
    the same answer). It looks at the hymn's meter, how much the melody moves, how many stanzas it has,
    how rich its harmony is and what its words speak of (praise or prayer), and returns {"opts": the
    settings, "why": the reasons in words, "character": alabanza | oracion | normal}."""
    ms = [m for m in data["measures"] if not m["silent"]]
    if not ms:
        return {"opts": {}, "why": [], "character": "normal"}
    time = ms[min(1, len(ms) - 1)]["time"]   # (the first measure may be a pickup)
    compound, beats = _compound(time), int(time[0])
    beat = beat_q(time)
    sop = next((v["notes"] for v in data["voices"] if v["id"] == "soprano"), [])
    sung = sum(m["length"] for m in ms)
    per_beat = len(sop) / max(1.0, sung / beat)   # notes of the melody per beat
    stanzas = max(1, len(stanza_starts(data)))
    segs = harmony(data)
    chords_per_beat = len(segs) / max(1.0, sung / beat)
    words = _lyric_text(data) + " " + _plain(data.get("title") or "")
    praise = _count_words(words, _PRAISE, _PRAISE_WORDS)
    prayer = _count_words(words, _PRAYER, _PRAYER_WORDS)
    n_words = max(30, len(words.split()))
    keys = {m.get("key") for m in ms}
    why = []
    score = (praise - prayer) * 100 / n_words   # per hundred words: a long hymn is not «more» of anything
    if per_beat >= 1.4:
        score += 1.5
    elif per_beat <= 0.85:
        score -= 1.5
    if compound:
        score -= 1   # 6/8, 9/8, 12/8: rocking, rarely a march
    character = ("alabanza" if score >= 3.5 and praise >= 2 else
                 "oracion" if (score <= -3 and prayer >= 2) or (per_beat <= 0.75 and praise == 0) else "normal")
    why.append({"alabanza": "La letra habla de alabanza o victoria y la melodía se mueve: se acompaña con fuerza.",
                "oracion": "La letra es de oración o consagración (o la melodía va tranquila): se acompaña suave.",
                "normal": "Ni marcha ni oración: entra suave y crece de estrofa en estrofa."}[character]
               + f" (palabras de alabanza: {praise}, de oración: {prayer}; notas por tiempo: {per_beat:.1f})")
    o = {"clean": True, "intro_kind": "propia", "fills": True, "rit": True, "sus": True, "walk": True, "colors": True,
         "cad64": True, "relay": False, "descant": False, "stagger": False, "parts": False, "melody": False,
         "move": "", "wide": False, "modulate": 0, "variant": 1}
    # harmony: passing chords only where the hymn's own harmony is plain (one chord a beat or less)
    o["passing"] = 1 if chords_per_beat < 0.55 else 0
    why.append("La armonía del himno es sencilla: el piano agrega algunos acordes de paso donde no chocan."
               if o["passing"] else "La armonía del himno ya es rica: el piano no le agrega acordes de paso.")
    # in 2 and 4 beats the left hand of the pianists who arrange for choir (30 arrangements measured, 2026-12-07):
    # calm, the bass on the strong beats, chords that leave the tune to the singers
    pianist = beats in (2, 4) and not compound
    if character == "oracion":
        o.update(style="pianista" if pianist else "arpegio", variant=3 if pianist else (3 if not compound else 1),
                 dyn="suave", opening="suave", ending="amen", grow=True, figures=False, seconds=True, climb=False,
                 fills="negras")
        why.append(("Como un pianista, lo más quieto: un bajo por acorde y acordes sostenidos que dejan la melodía "
                    "al coro" if pianist else "Acordes desplegados tranquilos")
                   + ", entrada suave, rellenos tranquilos (en negras) y el Amén al final.")
    elif character == "alabanza":
        o.update(style="marcado" if beats in (2, 4) and not compound else "arpegio", dyn="marcha", opening="directo",
                 ending="fuerte" if stanzas <= 2 else "grande", grow=True, figures=True, seconds=False,
                 climb=True, colors=False)
        why.append(("«Bajo marcado» (bajo grave y corcheas que suben, la derecha en cada tiempo)"
                    if o["style"] == "marcado" else "Figuras del pianista que crecen de estrofa en estrofa")
                   + ", bajo que sube antes de cada estrofa y final fuerte.")
    else:
        style = "alternando" if beats == 3 and not compound else "pianista" if pianist else "arpegio"
        o.update(style=style, dyn="auto", opening="suave", ending="subida" if stanzas >= 3 else "amen", grow=True,
                 figures=True, seconds=True, climb=stanzas >= 2)
        why.append({"alternando": "En 3/4, «Alternando» (el bajo y el acorde por turnos), como en los arreglos de coro. ",
                    "pianista": "«Como un pianista»: la mano izquierda tranquila (el bajo en los tiempos fuertes, "
                                "fundamental y quinta) y acordes sostenidos que dejan la melodía al coro, como en los "
                                "arreglos para coro y piano. ",
                    }.get(style, "Figuras del pianista que cambian por estrofa. ")
                   + "Cadencias como en los arreglos.")
    if o["style"] in ("alternando", "marcado", "pianista", "moderno"):   # those are a pianist's figure already: no other on top
        o["figures"] = False
    if per_beat >= 1.8:   # a busy melody: no runs over it, the piano stays out of its way
        o["fills"] = False
        why.append("La melodía tiene muchas notas: sin rellenos, para no estorbarla.")
    if len(keys) > 1:
        why.append("El himno cambia de tonalidad: el piano prepara cada cambio.")
    minor, written = minor_key(data)
    o["mode"] = "auto"
    if minor:
        why.append("El himno está en tono menor: el piano lo acompaña en menor (la segunda mayor con la sensible "
                   "para las cadencias, el cuarto grado menor)"
                   + (", y termina en mayor como el himno (tercera de picardía)." if written else "."))
    return {"opts": o, "why": why, "character": character}
