"""Complete the voices of a solo, a duet or a trio: add the missing ones up to the four of the choir.

Two steps, both with what was MEASURED in the hymns the user wrote by hand (OneDrive/himnos, 36 hymns,
`tools/revisar/voces/medir.py`), not with rules made up:

1. The chords: one per beat, chosen with the tables in `fill_tables.py` (which chord goes with each note of the
   melody on a strong beat, a weak beat and at the end of a phrase; which chord follows which), by Viterbi.
   The voices already written must fit the chord; a stanza ends on the tonic.
2. The voices: on every note of the melody (they sing with it: the alto attacks with the soprano 97 % of the
   time, the tenor and the bass 88 %) the notes of the chord for the missing voices, by dynamic programming:
   in their range (the 5-95 % of each voice in the hymns), no crossing, the root doubled, the bass on the root
   (66 %) or the third (15 %), short steps (alto and tenor move by step or stay 80 % of the time), no parallel
   fifths or octaves (1.4 % in the hymns), the leading tone up to the tonic and the seventh down.
   Where the melody has a passing note (outside the chord) the others hold their note.

`complete(cs, fill)` changes the ChoralScore in place: the voices in `fill` are replaced by the new ones.
"""

from __future__ import annotations

import math
from fractions import Fraction

from .score import VOICES, ChoralScore, Event, F

EPS = 1e-6
_MAJOR = (0, 2, 4, 5, 7, 9, 11)

# the chords Coralis may choose, as (root above the tonic of the key signature, quality)
SHAPES = {"M": (0, 4, 7), "m": (0, 3, 7), "7": (0, 4, 7, 10), "m7": (0, 3, 7, 10), "dim": (0, 3, 6)}
VOCAB = [(0, "M"), (2, "m"), (4, "m"), (5, "M"), (7, "M"), (9, "m"), (7, "7"), (2, "m7"), (2, "M"), (2, "7"),
         (4, "M"), (4, "7"), (0, "7"), (9, "M"), (9, "7"), (11, "dim"), (9, "m7"), (5, "m")]

# a minor hymn uses the tables by function, degree for degree: the tune's notes and the chords are moved to
# the major key of the same tonic (i ↔ I, ii° ↔ ii, III ↔ iii, iv ↔ IV, V ↔ V, VI ↔ vi, vii° ↔ vii°)
MINOR_NOTE = {0: 0, 1: 1, 2: 2, 3: 4, 4: 3, 5: 5, 6: 6, 7: 7, 8: 9, 9: 8, 10: 10, 11: 11}
MINOR_CHORD = {"0M": (0, "m"), "2m": (2, "dim"), "4m": (3, "M"), "5M": (5, "m"), "7M": (7, "M"), "9m": (8, "M"),
               "77": (7, "7"), "2m7": (2, "dim"), "2M": (2, "M"), "27": (2, "7"), "4M": (3, "M"), "47": (3, "7"),
               "07": (0, "7"), "9M": (8, "M"), "97": (8, "M"), "11dim": (11, "dim"), "9m7": (8, "M"), "5m": (5, "m"),
               "4m7": (3, "M"), "0m": (0, "m")}

# a secondary dominant goes to the chord it is the dominant of (II → V, III → vi, I7 → IV, VI → ii)
RESOLVES = {"2M": {"7M", "77"}, "27": {"7M", "77"}, "4M": {"9m", "9m7"}, "47": {"9m", "9m7"}, "07": {"5M", "5m"},
            "9M": {"2m", "2m7", "2M", "27"}, "97": {"2m", "2m7", "2M", "27"}}

# the range of every voice in the hymns (midi): hard limits and the usual 5-95 % with the median
RANGES = {"soprano": (57, 79, 60, 74, 67), "alto": (53, 74, 57, 69, 63),
          "tenor": (45, 67, 50, 62, 57), "bass": (36, 62, 43, 59, 51)}
# a men's quartet (the tune under D4): 1st tenor, 2nd tenor, baritone, bass
MEN = {"soprano": (50, 72, 53, 67, 60), "alto": (47, 69, 50, 64, 57),
       "tenor": (43, 64, 46, 60, 52), "bass": (34, 57, 38, 53, 45)}

# who sings (the user, 2026-12-12: a tune for women → mixed choir or women's duet/trio/quartet; a tune for men
# → men's quartet, duet or trio). Every ensemble: the score slots it uses (top to bottom), the names and clefs
# of those parts, their ranges, whether the lowest one is a real bass, and whether it is for men's voices.
_S2 = (55, 76, 58, 72, 64)       # second soprano
_A2 = (50, 72, 53, 67, 59)       # second alto
_MEN2 = (45, 67, 48, 62, 55)     # the second voice of a men's duet
ENSEMBLES = {
    "coro": {"slots": ("soprano", "alto", "tenor", "bass"), "names": ("Soprano", "Alto", "Barítono", "Bajo"),
             "clefs": ("G", "G", "F", "F"), "ranges": RANGES, "bass": True, "men": False},
    "duo_f": {"slots": ("soprano", "alto"), "names": ("Primera voz", "Segunda voz"), "clefs": ("G", "G"),
              "ranges": {"soprano": RANGES["soprano"], "alto": RANGES["alto"]}, "bass": False, "men": False},
    "trio_f": {"slots": ("soprano", "alto", "tenor"), "names": ("Primera soprano", "Segunda soprano", "Alto"),
               "clefs": ("G", "G", "G"), "ranges": {"soprano": RANGES["soprano"], "alto": _S2,
                                                   "tenor": RANGES["alto"]}, "bass": False, "men": False},
    "cuarteto_f": {"slots": ("soprano", "alto", "tenor", "bass"),
                   "names": ("Primera soprano", "Segunda soprano", "Primera alto", "Segunda alto"),
                   "clefs": ("G", "G", "G", "G"), "ranges": {"soprano": RANGES["soprano"], "alto": _S2,
                                                           "tenor": RANGES["alto"], "bass": _A2},
                   "bass": False, "men": False},
    "cuarteto": {"slots": ("soprano", "alto", "tenor", "bass"),
                 "names": ("Primer tenor", "Segundo tenor", "Barítono", "Bajo"),
                 "clefs": ("G8vb", "G8vb", "F", "F"), "ranges": MEN, "bass": True, "men": True},
    "trio_m": {"slots": ("soprano", "tenor", "bass"), "names": ("Tenor", "Barítono", "Bajo"),
               "clefs": ("G8vb", "F", "F"), "ranges": {"soprano": MEN["soprano"], "tenor": MEN["tenor"],
                                                       "bass": MEN["bass"]}, "bass": True, "men": True},
    "duo_m": {"slots": ("soprano", "tenor"), "names": ("Primera voz", "Segunda voz"), "clefs": ("G8vb", "G8vb"),
              "ranges": {"soprano": MEN["soprano"], "tenor": _MEN2}, "bass": False, "men": True},
}
FOR_WOMEN = ("coro", "duo_f", "trio_f", "cuarteto_f")
FOR_MEN = ("cuarteto", "duo_m", "trio_m")


HELD = 4   # the tables count how long a chord has sounded up to this many beats


def chord_key(root: int, quality: str) -> str:
    return f"{root}{quality}"


def tonic_pc(fifths: int) -> int:
    return (7 * fifths) % 12


def beat_q(time) -> float:
    n, d = time
    if d == 8 and n % 3 == 0 and n > 3:
        return 1.5
    return 4 / d


# --------------------------------------------------------------------------- the score as a timeline
def timeline(cs: ChoralScore) -> dict:
    """The measures and the notes of every voice in quarter notes from the start (tied notes joined), with
    whether each note carries a syllable and its text (for the ends of phrases)."""
    measures, voices = [], {v: [] for v in VOICES}
    t = 0.0
    for i, m in enumerate(cs.measures):
        # a pickup lasts what it holds (its notes start at 0); Coralis writes it as a whole measure with rests
        length = float(m.duration if m.pickup and m.duration else m.bar_length)
        silent = not any(not e.is_rest for evs in m.voices.values() for e in evs)
        measures.append({"index": i, "start": t, "length": length, "time": tuple(m.time), "key": m.key_fifths,
                         "silent": silent})
        for v in VOICES:
            notes = voices[v]
            for e in m.voices.get(v, []):
                if e.is_rest or e.midi is None:
                    continue
                start = t + float(e.offset)
                if e.tie in ("stop", "continue") and notes and notes[-1]["midi"] == e.midi \
                        and abs(notes[-1]["start"] + notes[-1]["dur"] - start) < EPS:
                    notes[-1]["dur"] += float(e.duration)
                    continue
                text = e.lyrics.get(1, ("", ""))[0] if e.lyrics else ""
                notes.append({"start": start, "dur": float(e.duration), "midi": e.midi,
                              "syl": bool(e.lyrics) and not e.slur_cont, "text": text})
        t += length
    return {"measures": measures, "voices": voices}


def at(notes: list[dict], t: float) -> dict | None:
    for n in notes:
        if n["start"] <= t + EPS < n["start"] + n["dur"]:
            return n
        if n["start"] > t + EPS:
            return None
    return None


def phrase_ends(notes: list[dict], measures: list[dict]) -> set[float]:
    """Starts of the notes that end a phrase: before a rest, as long as a whole measure, with a comma or a
    period in their syllable, the last one."""
    out = set()
    for i, n in enumerate(notes):
        nxt = notes[i + 1] if i + 1 < len(notes) else None
        m = next((m for m in reversed(measures) if m["start"] <= n["start"] + EPS), measures[0])
        if (nxt is None or nxt["start"] - (n["start"] + n["dur"]) > 0.4 or n["dur"] >= m["length"] - EPS
                or any(c in n.get("text", "") for c in ",.;:!?")):
            out.add(round(n["start"], 4))
    return out


def beats(data: dict, melody: list[dict]) -> list[dict]:
    """Every beat of the measures with music: {t, end, key, strength (fin|fuerte|debil), measure}."""
    ends = phrase_ends(melody, data["measures"])
    out = []
    for m in data["measures"]:
        if m["silent"]:
            continue
        b = beat_q(m["time"])
        t = m["start"]
        while t < m["start"] + m["length"] - EPS:
            end = min(t + b, m["start"] + m["length"])
            n = at(melody, t)
            fin = n is not None and round(n["start"], 4) in ends and n["start"] >= t - EPS
            strength = "fin" if fin else "fuerte" if abs(t - m["start"]) < EPS else "debil"
            out.append({"t": t, "end": end, "key": m["key"], "strength": strength, "measure": m["index"]})
            t = end
    return out


# --------------------------------------------------------------------------- 1. the chords
def _log(p: float) -> float:
    return math.log(max(p, 1e-9))


def _prob(table: dict, key: str, chord: str, prior: dict, alpha: float = 3.0) -> float:
    row = table.get(key, {})
    n = sum(row.values())
    return (row.get(chord, 0) + alpha * prior.get(chord, 0.002)) / (n + alpha)


def choose_chords(data: dict, given: dict[str, list[dict]], melody: list[dict], tables: dict,
                  minor: bool = False) -> list[dict]:
    """The chord of every beat (Viterbi over the measured tables): [{t, end, key, root, quality, chord}]
    with `root` as a pitch class."""
    bs = beats(data, melody)
    if not bs:
        return []
    prior = tables["prior"]
    vocab = [chord_key(r, q) for r, q in VOCAB]
    shapes = {chord_key(r, q): (r, q) for r, q in VOCAB}
    # the last beat with music of every stanza (before a silent measure, and the very last)
    last = set()
    for i, b in enumerate(bs):
        nxt = bs[i + 1] if i + 1 < len(bs) else None
        if nxt is None or nxt["t"] - b["end"] > EPS:
            # the beat where the last note of the stanza starts
            n = None
            k = i
            while k >= 0 and n is None:
                n = at(melody, bs[k]["t"])
                k -= 1
            if n is not None:
                last.update(j for j in range(len(bs)) if bs[j]["t"] >= n["start"] - EPS and j <= i)
    home = chord_key(0, "M")   # (in a minor hymn too: the tables speak of the major key of the same tonic)

    def tonic_of(b: dict) -> int:
        return (tonic_pc(b["key"]) + (9 if minor else 0)) % 12

    def real(b: dict, c: str) -> tuple[int, str]:
        """(root pitch class, quality) of a chord of the tables on this beat."""
        r, q = shapes[c]
        if minor:
            r, q = MINOR_CHORD.get(c, (r, q))
        return (tonic_of(b) + r) % 12, q

    # the first strong beat of every stanza (after the pickup) is on the tonic
    first = set()
    for i, b in enumerate(bs):
        if i == 0 or b["t"] - bs[i - 1]["end"] > EPS:
            j = next((j for j in range(i, len(bs)) if bs[j]["strength"] != "debil" and at(melody, bs[j]["t"])), None)
            if j is not None:
                first.add(j)
    # P(note | chord) on each kind of beat, from the tables (which count chord and note together); with few
    # cases of a chord it leans on its shape: its own notes are most of what the tune sings over it (else the
    # rare chords, seen a few times, won over the plain ones)
    counts: dict[str, dict[str, dict[str, int]]] = {}
    for strength, rows in tables["emit"].items():
        per = counts.setdefault(strength, {})
        for rel, row in rows.items():
            for c, n in row.items():
                per.setdefault(c, {})[rel] = per.get(c, {}).get(rel, 0) + n

    def shape_prob(c: str, rel: int) -> float:
        r, q = shapes[c]
        own = {(r + x) % 12 for x in SHAPES[q]}
        return 0.85 / len(own) if rel in own else 0.15 / (12 - len(own))

    def note_prob(strength: str, c: str, rel: int, beta: float = 24.0) -> float:
        row = counts.get(strength, {}).get(c, {})
        n = sum(row.values())
        return (row.get(str(rel), 0) + beta * shape_prob(c, rel)) / (n + beta)

    def tonic_of(b: dict) -> int:
        return (tonic_pc(b["key"]) + (9 if minor else 0)) % 12

    def real(b: dict, c: str) -> tuple[int, str]:
        """(root pitch class, quality) of a chord of the tables on this beat."""
        r, q = shapes[c]
        if minor:
            r, q = MINOR_CHORD.get(c, (r, q))
        return (tonic_of(b) + r) % 12, q

    # the first strong beat of every stanza (after the pickup) is on the tonic
    first = set()
    for i, b in enumerate(bs):
        if i == 0 or b["t"] - bs[i - 1]["end"] > EPS:
            j = next((j for j in range(i, len(bs)) if bs[j]["strength"] != "debil" and at(melody, bs[j]["t"])), None)
            if j is not None:
                first.add(j)
    # how often each chord is on each kind of beat: the tables say P(chord | note), the model needs
    # P(note | chord) = P(chord | note) P(note) / P(chord) (else the commonest chord, I, wins every beat)
    base = {}
    for strength, rows in tables["emit"].items():
        tot = {}
        for row in rows.values():
            for c, n in row.items():
                tot[c] = tot.get(c, 0) + n
        n = sum(tot.values()) or 1
        base[strength] = {c: (tot.get(c, 0) + 3.0 * prior.get(c, 0.002)) / (n + 3.0) for c in vocab}

    def emit(i: int, c: str) -> float:
        b = bs[i]
        tonic = tonic_of(b)
        root, q = real(b, c)
        pcs = {(root + x) % 12 for x in SHAPES[q]}
        score = 0.0
        n = at(melody, b["t"])
        if n is not None:
            rel = (n["midi"] - tonic) % 12
            if minor:
                rel = MINOR_NOTE[rel]
            score += _log(note_prob(b["strength"], c, rel))
            if n["midi"] % 12 not in pcs:
                score -= 3.0
        else:
            score += _log(prior.get(c, 0.002))
        # the other notes of the melody inside the beat: passing notes may be outside the chord
        for m in melody:
            if b["t"] + EPS < m["start"] < b["end"] - EPS and m["midi"] % 12 not in pcs:
                score -= 0.7
        for v, notes in given.items():
            g = at(notes, b["t"])
            if g is not None and g["midi"] % 12 not in pcs:
                score -= 4.0
        if i in last:
            score += 0.0 if c == home else -12.0
        if i in first and c != home:
            score -= 3.0
        return score

    def stay(i: int, h: int) -> float:
        """log P(the chord goes on | the beat's strength, beats it has sounded)."""
        row = tables["trans"].get("stay:" + bs[i]["strength"], {}).get(str(min(h, HELD)), {})
        n = row.get("stay", 0) + row.get("change", 0)
        return (row.get("stay", 0) + 1) / (n + 2)

    def nxt(a: str, c: str) -> float:
        row = {k: v for k, v in tables["trans"].get("next", {}).get(a, {}).items() if k != a}
        n = sum(row.values())
        p = (row.get(c, 0) + 3.0 * prior.get(c, 0.002)) / (n + 3.0)
        if a in RESOLVES and c not in RESOLVES[a]:
            p *= 0.03
        return p

    # states: (chord, beats it has sounded, capped)
    score = {(c, 1): emit(0, c) + _log(prior.get(c, 0.002)) for c in vocab}
    back: list[dict] = []
    for i in range(1, len(bs)):
        new_stanza = bs[i]["t"] - bs[i - 1]["end"] > EPS
        emits = {c: emit(i, c) for c in vocab}
        new, ptr = {}, {}
        # the best way to change into each chord
        for c in vocab:
            best, arg = -math.inf, None
            for (a, h), sc in score.items():
                if a == c and not new_stanza:
                    continue
                p = sc + (_log(prior.get(c, 0.002)) if new_stanza else _log(1 - stay(i, h)) + _log(nxt(a, c)))
                if p > best:
                    best, arg = p, (a, h)
            new[(c, 1)], ptr[(c, 1)] = best + emits[c], arg
        if not new_stanza:
            for (a, h), sc in score.items():
                k = (a, min(h + 1, HELD))
                p = sc + _log(stay(i, h)) + emits[a]
                if p > new.get(k, -math.inf):
                    new[k], ptr[k] = p, (a, h)
        score = new
        back.append(ptr)
    st = max(score, key=score.get)
    path = [st[0]]
    for ptr in reversed(back):
        st = ptr[st]
        path.append(st[0])
    path.reverse()
    out = []
    for i, (b, c) in enumerate(zip(bs, path)):
        root, q = real(b, c)
        out.append({**b, "root": root, "quality": q, "chord": c, "rel": shapes[c][0], "tonic": tonic_of(b),
                    "final": i in last})
    return out


# --------------------------------------------------------------------------- 2. the voices
def _slices(data: dict, chords: list[dict], melody: list[dict], given: dict[str, list[dict]]) -> list[dict]:
    """The moments where something can change: every note of the melody (and of the voices written) and every
    beat; each with its chord, the melody's note, the written ones, and whether the new voices attack there."""
    cuts = set()
    for b in chords:
        cuts.add(round(b["t"], 6))
        cuts.add(round(b["end"], 6))
    for notes in [melody, *given.values()]:
        for n in notes:
            cuts.add(round(n["start"], 6))
            cuts.add(round(n["start"] + n["dur"], 6))
    for m in data["measures"]:
        cuts.add(round(m["start"], 6))
        cuts.add(round(m["start"] + m["length"], 6))
    cuts = sorted(cuts)
    out = []
    prev_chord = None
    for a, z in zip(cuts, cuts[1:]):
        if z - a < EPS:
            continue
        b = next((b for b in chords if b["t"] <= a + EPS < b["end"]), None)
        mel = at(melody, a)
        if b is None or mel is None:
            out.append({"t": a, "end": z, "rest": True})
            prev_chord = None
            continue
        pcs = {(b["root"] + x) % 12 for x in SHAPES[b["quality"]]}
        mel_attack = abs(mel["start"] - a) < EPS
        change = prev_chord is None or prev_chord is not b and prev_chord["chord"] != b["chord"]
        # the new voices sing a new note with every syllable of the melody and where the chord changes;
        # on a passing note of the melody (not in the chord, off the beat) or under a melisma they hold
        passing = mel["midi"] % 12 not in pcs and abs(a - b["t"]) > EPS
        attack = change or (mel_attack and (mel["syl"] or not any(n.get("syl") for n in melody)) and not passing)
        out.append({"t": a, "end": z, "rest": False, "chord": b, "pcs": pcs, "mel": mel["midi"],
                    "mel_attack": mel_attack, "attack": attack, "change": change,
                    "given": {v: (g["midi"] if (g := at(notes, a)) else None) for v, notes in given.items()},
                    "key": b["key"]})
        prev_chord = b
    return out


def _leading_tone(s: dict) -> int:
    return (s["chord"]["tonic"] + 11) % 12


def _static_cost(s: dict, pitches: dict[str, int], fill: list[str], ranges: dict,
                 used: tuple = VOICES, true_bass: bool = True) -> float:
    c = 0.0
    root = s["chord"]["root"]
    q = s["chord"]["quality"]
    for v in fill:
        p = pitches[v]
        lo, hi, slo, shi, med = ranges[v]
        if p < slo:
            c += 1.0 * (slo - p)
        if p > shi:
            c += 1.0 * (p - shi)
        c += 0.06 * abs(p - med)
    order = [pitches[v] for v in used]
    n_used = len(order)
    for k in range(n_used - 1):
        if order[k] < order[k + 1]:
            return math.inf
        if order[k] == order[k + 1]:
            c += 3.0
        if order[k] - order[k + 1] > (19 if k == n_used - 2 and true_bass else 12):
            c += 2.0 if k == n_used - 2 and true_bass else 3.0
    pcs = [p % 12 for p in order]
    tones = {(root + x) % 12: x for x in SHAPES[q]}
    have = set(pcs)
    third = next(t for t, x in tones.items() if x in (3, 4))
    if n_used == 2:
        # a duet: thirds and sixths; an open fifth or an octave only now and then
        if len(have) < 2:
            c += 3.0
        if third not in have:
            c += 2.0
        if (order[0] - order[1]) % 12 in (5, 7):
            c += 1.0
    else:
        if root not in have:
            c += 6.0 if n_used == 4 else 3.0
        if third not in have:
            c += 5.0
    fifth = next((t for t, x in tones.items() if x in (6, 7)), None)
    if fifth is not None and fifth not in have and n_used == 4:
        c += 0.5
    seventh = next((t for t, x in tones.items() if x == 10), None)
    if seventh is not None and seventh not in have and n_used == 4:
        c += 1.5
    for pc in have:
        n = pcs.count(pc)
        if n < 2:
            continue
        x = tones.get(pc)
        if pc == _leading_tone(s) and s["chord"]["rel"] in (7, 11) or x == 10:
            c += 6.0 * (n - 1)
        elif x in (3, 4):
            c += (0.8 if q in ("m", "m7") else 2.0) * (n - 1)
        elif x in (6, 7):
            c += 0.8 * (n - 1)
    bass = tones.get(pcs[-1])
    if bass is None:
        return math.inf
    if not true_bass:
        # no bass voice (women's voices, a men's duet): the lowest one may be on the third
        if s["chord"].get("final") and bass not in (0, 3, 4):
            c += 4.0
        if bass in (6, 7, 10):
            c += 1.5
        return c
    if s["chord"].get("final") and bass != 0:   # a stanza ends on the root
        return math.inf
    if bass != 0 and s["chord"]["strength"] == "fin":
        c += 2.0
    if bass in (3, 4):
        c += 1.8
    elif bass in (6, 7):
        c += 4.0
    elif bass == 10:
        c += 4.0
    return c


_STEP = {0: 0.0, 1: 0.3, 2: 0.3, 3: 1.0, 4: 1.0, 5: 1.8, 6: 3.0, 7: 2.5}
_BASS_STEP = {0: 0.0, 1: 0.4, 2: 0.4, 3: 0.9, 4: 0.9, 5: 1.0, 6: 3.0, 7: 1.0, 12: 1.6}


def _move_cost(a: dict, s: dict, pa: dict[str, int], pb: dict[str, int], fill: list[str],
               used: tuple = VOICES, true_bass: bool = True) -> float:
    c = 0.0
    for v in fill:
        d = abs(pb[v] - pa[v])
        table = _BASS_STEP if v == used[-1] and true_bass else _STEP
        c += table.get(d, 2.5 + 0.6 * (d - 7))
    # parallel fifths and octaves: two voices that both move and keep the interval
    for i, x in enumerate(used):
        for y in used[i + 1:]:
            if x not in fill and y not in fill:
                continue
            if pa[x] == pb[x] or pa[y] == pb[y]:
                continue
            i0, i1 = (pa[x] - pa[y]) % 12, (pb[x] - pb[y]) % 12
            if i0 == i1 == 7:
                c += 7.0
            elif i0 == i1 == 0:
                c += 8.0
    # the leading tone of a dominant goes up to the tonic, its seventh down by step
    ca, cb = a["chord"], s["chord"]
    if ca["rel"] in (7, 11) and cb["rel"] in (0, 9) and ca is not cb:
        lt = _leading_tone(a)
        for v in fill:
            if pa[v] % 12 == lt:
                if pb[v] - pa[v] != 1:
                    c += 1.2 if v not in (used[0], used[-1]) else 2.5
        if ca["quality"] == "7":
            sev = (ca["root"] + 10) % 12
            for v in fill:
                if pa[v] % 12 == sev and not (-2 <= pb[v] - pa[v] <= -1):
                    c += 2.5
    return c


def _candidates(s: dict, fill: list[str], ranges: dict) -> list[dict[str, int]]:
    per = []
    for v in fill:
        lo, hi = ranges[v][0], ranges[v][1]
        per.append([p for p in range(lo, hi + 1) if p % 12 in s["pcs"]])
    states = [{}]
    for v, ps in zip(fill, per):
        states = [{**st, v: p} for st in states for p in ps]
    return states


def voice(slices: list[dict], fill: list[str], ranges: dict, beam: int = 40, used: tuple = VOICES,
          true_bass: bool = True) -> list[dict | None]:
    """The pitches of the new voices on every slice (None where they rest), by dynamic programming."""
    layers: list[list[tuple[float, dict, int]]] = []   # per slice: (cost, pitches, back pointer)
    for k, s in enumerate(slices):
        if s["rest"]:
            layers.append([])
            continue
        prev = layers[-1] if layers else []
        prev_s = slices[k - 1] if k else None
        if prev and not s["attack"]:
            # holding: the same notes
            layers.append([(cost, pitches, j) for j, (cost, pitches, _) in enumerate(prev)])
            continue
        out = []
        for st in _candidates(s, fill, ranges):
            full = _complete(st, s, fill, used)
            if full is None:
                continue
            base = _static_cost(s, full, fill, ranges, used, true_bass)
            if base == math.inf:
                continue
            if not prev:
                out.append((base, full, -1))
                continue
            best, arg = math.inf, -1
            for j, (cost, pp, _) in enumerate(prev):
                m = cost + _move_cost(prev_s, s, pp, full, fill, used, true_bass)
                if m < best:
                    best, arg = m, j
            out.append((best + base, full, arg))
        out.sort(key=lambda x: x[0])
        if not out and prev:   # nothing fits (a strange chord): hold
            out = [(cost, pitches, j) for j, (cost, pitches, _) in enumerate(prev)]
        layers.append(out[:beam])
    # back from the end of every run of slices with music
    result: list[dict | None] = [None] * len(slices)
    k = len(slices) - 1
    while k >= 0:
        if not layers[k]:
            k -= 1
            continue
        j = 0
        while k >= 0 and layers[k]:
            cost, pitches, back = layers[k][j]
            result[k] = pitches
            j = back
            k -= 1
    return result


def _complete(st: dict, s: dict, fill: list[str], used: tuple = VOICES) -> dict | None:
    """The pitches of a slice (the voices that sing): the new ones, the melody and the voices written."""
    full = {}
    for v in used:
        if v in fill:
            full[v] = st[v]
        elif v == "soprano":
            full[v] = s["given"].get("soprano") or s["mel"]
        else:
            g = s["given"].get(v)
            if g is None:
                return None
            full[v] = g
    return full


# --------------------------------------------------------------------------- back into the score
def _write(cs: ChoralScore, data: dict, slices: list[dict], result: list, fill: list[str],
           lyrics: bool, melody_voice: str) -> None:
    starts = [m["start"] for m in data["measures"]]
    per_measure = {v: [[] for _ in cs.measures] for v in fill}
    mel_events = {}   # offset in the score -> melody event (for the words)
    for i, m in enumerate(cs.measures):
        for e in m.voices.get(melody_voice, []):
            if e.is_attack:
                mel_events[(i, e.offset)] = e
    for v in fill:
        prev_pitch = None
        for s, r in zip(slices, result):
            i = max(k for k, x in enumerate(starts) if x <= s["t"] + EPS)
            off = F(round(s["t"] - starts[i], 6))
            dur = F(round(s["end"] - s["t"], 6))
            if r is None:
                per_measure[v][i].append(Event(off, dur))
                prev_pitch = None
                continue
            p = r[v]
            hold = prev_pitch == p and not s["attack"]
            step, alt, name = spell(p, s["chord"], s["key"])
            ev = Event(off, dur, pitch=name, midi=p, step=step, alter=float(alt))
            if hold:
                ev.tie = "stop"
            if lyrics and not hold:
                src = mel_events.get((i, off))
                if src is not None and src.lyrics:
                    ev.lyrics = dict(src.lyrics)
            per_measure[v][i].append(ev)
            prev_pitch = p
        # ties: a note followed by a held one starts (or continues) the tie
        flat = [e for evs in per_measure[v] for e in evs]
        for a, b in zip(flat, flat[1:]):
            if b.tie == "stop" and not a.is_rest:
                a.tie = "continue" if a.tie == "stop" else "start"
        for i, m in enumerate(cs.measures):
            m.voices[v] = _merge(per_measure[v][i])


def _merge(evs: list[Event]) -> list[Event]:
    """Join a held note with the one before it inside the measure when the sum is a plain figure, and the
    rests that follow each other."""
    plain = {F(x) for x in (0.25, 0.5, 0.75, 1, 1.5, 2, 3, 4, 6)}
    out: list[Event] = []
    for e in evs:
        if out:
            a = out[-1]
            joined = a.duration + e.duration
            if a.is_rest and e.is_rest and joined in plain:
                a.duration = joined
                continue
            if (not e.is_rest and e.tie in ("stop", "continue") and a.midi == e.midi
                    and a.tie in ("start", "continue") and joined in plain and not e.lyrics):
                a.duration = joined
                a.tie = {("start", "stop"): None, ("start", "continue"): "start",
                         ("continue", "stop"): "stop", ("continue", "continue"): "continue"}[(a.tie, e.tie)]
                continue
        out.append(e)
    return out


_LETTERS = "CDEFGAB"
_NATURAL = {"C": 0, "D": 2, "E": 4, "F": 5, "G": 7, "A": 9, "B": 11}
_STEPS = {0: 0, 3: 2, 4: 2, 5: 3, 6: 4, 7: 4, 8: 4, 9: 6, 10: 6, 11: 6}


def _scale(fifths: int) -> dict[int, tuple[str, int]]:
    """pitch class -> (letter, alteration) of the notes of the key signature."""
    sharps, flats = "FCGDAEB"[:max(fifths, 0)], "BEADGCF"[:max(-fifths, 0)]
    out = {}
    for L in _LETTERS:
        alt = 1 if L in sharps else -1 if L in flats else 0
        out[(_NATURAL[L] + alt) % 12] = (L, alt)
    return out


def spell(midi: int, chord: dict, fifths: int) -> tuple[str, int, str]:
    """(step, alteration, music21 name) of a chord tone, spelled from the chord's root (the third of A major
    is C♯, never D♭), the root from the key signature (or the degree under it, raised: the leading tone)."""
    sc = _scale(fifths)
    root = chord["root"]
    if root in sc:
        rl, _ = sc[root]
    elif (root - 1) % 12 in sc:
        rl = sc[(root - 1) % 12][0]
    else:
        rl = sc[(root + 1) % 12][0]
    x = (midi - root) % 12
    letter = _LETTERS[(_LETTERS.index(rl) + _STEPS.get(x, 0)) % 7] if x in _STEPS else None
    if letter is None or x not in {(i) for i in SHAPES[chord["quality"]]}:
        if midi % 12 in sc:
            letter = sc[midi % 12][0]
        else:
            letter = sc[(midi - 1) % 12][0] if (midi - 1) % 12 in sc else sc[(midi + 1) % 12][0]
    alt = (midi % 12 - _NATURAL[letter] + 6) % 12 - 6
    octave = (midi - alt) // 12 - 1
    return letter, alt, f"{letter}{'#' * alt if alt > 0 else '-' * -alt}{octave}"


# --------------------------------------------------------------------------- the entry point
def is_men(melody: list[dict]) -> bool:
    ps = sorted(n["midi"] for n in melody)
    return bool(ps) and ps[len(ps) // 2] < 62


# Krumhansl-Kessler key profiles (how well each degree fits a major / a minor key)
_KK_MAJOR = (6.35, 2.23, 3.48, 2.33, 4.38, 4.09, 2.52, 5.19, 2.39, 3.66, 2.29, 2.88)
_KK_MINOR = (6.33, 2.68, 3.52, 5.38, 2.60, 3.53, 2.54, 4.75, 3.98, 2.69, 3.34, 3.17)


def is_minor(data: dict, melody: list[dict], given: dict[str, list[dict]] | None = None) -> bool:
    """Whether the hymn is in the relative minor of its key signature. With the bass written, its last note
    says it (7 of the 36 hymns measured end with the bass on the relative minor: those are the minor ones).
    With the tune alone: which of the two keys its notes fit best (Krumhansl's profiles, by duration), and
    where every stanza ends."""
    if not melody:
        return False
    k = data["measures"][-1]["key"]
    tonic = tonic_pc(k)
    rel = (tonic + 9) % 12
    bass = (given or {}).get("bass")
    if bass:
        return bass[-1]["midi"] % 12 == rel
    weight = [0.0] * 12
    for n in melody:
        weight[n["midi"] % 12] += n["dur"]

    def corr(profile, t):
        xs = [weight[(t + i) % 12] for i in range(12)]
        mx, my = sum(xs) / 12, sum(profile) / 12
        num = sum((x - mx) * (y - my) for x, y in zip(xs, profile))
        den = math.sqrt(sum((x - mx) ** 2 for x in xs) * sum((y - my) ** 2 for y in profile)) or 1
        return num / den

    score = corr(_KK_MINOR, rel) - corr(_KK_MAJOR, tonic)
    last = melody[-1]["midi"] % 12
    if last == rel:
        score += 0.15
    elif last in (tonic, (tonic + 4) % 12):
        score -= 0.15
    if any(n["midi"] % 12 == (rel + 11) % 12 for n in melody):   # the raised leading tone of the minor
        score += 0.1
    return score > 0


def complete(cs: ChoralScore, fill: list[str], tables: dict | None = None, lyrics: bool = True,
             men: bool | None = None, mode: str = "auto", ensemble: str | None = None) -> dict:
    """Write new voices in `fill` (e.g. ["alto", "tenor", "bass"]) to the score, in place. The voices not in
    `fill` that have notes are kept and the new ones are made to fit them; the top one of them is the melody.
    Returns {"chords": [...], "men": bool}."""
    from .fill_tables import TABLES

    tables = tables or TABLES
    fill = [v for v in VOICES if v in fill]
    data = timeline(cs)
    kept = [v for v in VOICES if v not in fill and data["voices"][v]]
    if not kept:
        raise ValueError("no hay ninguna voz escrita para completar")
    melody_voice = kept[0]
    melody = data["voices"][melody_voice]
    given = {v: data["voices"][v] for v in kept if v != melody_voice}
    if melody_voice != "soprano" and "soprano" in fill:
        # the tune is lower than the soprano (only men written): the new voices go above too; the slices
        # treat the top voice written as the melody, the soprano is one of the new ones
        pass
    plan = ENSEMBLES.get(ensemble or "")
    if plan:
        used = tuple(plan["slots"])
        fill = [v for v in fill if v in used]
        men, ranges, true_bass = plan["men"], plan["ranges"], plan["bass"]
    else:
        used, true_bass = VOICES, True
        men = is_men(melody) if men is None else men
        ranges = MEN if men else RANGES
    minor = is_minor(data, melody, given) if mode not in ("mayor", "menor") else mode == "menor"
    chords = choose_chords(data, given, melody, tables, minor)
    slices = _slices(data, chords, melody, given)
    if melody_voice != "soprano":
        for s in slices:
            if not s["rest"]:
                s["given"][melody_voice] = s["mel"]
    result = voice(slices, fill, ranges, used=used, true_bass=true_bass)
    _write(cs, data, slices, result, fill, lyrics, melody_voice)
    return {"chords": chords, "men": men, "minor": minor}


# --------------------------------------------------------------------------- for the window
def _attacks(evs) -> list[tuple]:
    return [(e.offset, e.midi) for e in evs if e.is_attack]


def suggest(cs: ChoralScore) -> dict[str, str]:
    """{voice: why} for the voices to complete: the empty ones, and the ones that only copy a voice above
    (a solo or a unison written in both voices of a staff: Coralis puts the tune in both)."""
    out = {}
    notes = {v: [a for m in cs.measures for a in [(m.index, *x) for x in _attacks(m.voices.get(v, []))]]
             for v in VOICES}
    top = next((v for v in VOICES if notes[v]), None)
    for k, v in enumerate(VOICES):
        if v == top:
            continue
        if not notes[v]:
            out[v] = "vacía"
            continue
        for w in VOICES[:k]:
            if notes[w] and len(set(notes[v]) & set(notes[w])) >= 0.85 * len(notes[v]):
                out[v] = "copia"
                break
    return out


def to_rows(cs: ChoralScore, voices: list[str]) -> dict[str, dict[str, list]]:
    """The new voices as the editor saves a voice by hand (correcciones.json → rhythm): {measure index:
    {voice: [[onset, duration, pitch|None, tie, slur]]}}."""
    out: dict = {}
    for m in cs.measures:
        for v in voices:
            evs = m.voices.get(v, [])
            if evs:
                out.setdefault(str(m.index), {})[v] = [[str(e.offset), str(e.duration), e.pitch, e.tie, False]
                                                       for e in evs]
    return out
