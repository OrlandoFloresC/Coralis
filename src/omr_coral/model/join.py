"""Two measures with long silences joined into one (pedido del usuario, «El Alfarero»).

A measure where the singing stops early and the next one where it starts late: what is sung in the
next one fits in the silence of the first, at the same place in the measure. Joining them takes
one measure of silence away and everything after comes a measure earlier.

The rule, voice by voice: the last note of measure k ends no later than the place in the measure
where the first note of measure k+1 starts. Never across a change of section (chorus ↔ verse:
a different number of lyric lines), a sign (repeat, ending, segno, coda, double bar, jump…), or a
change of time or key signature.

Works on `notas.json` (the score as it stands, every correction applied). The join is saved as
corrections the pipeline already knows: the merged notes as «rhythm» of measure k, the words of
both as «lyrics» (and «voice_lyrics» where a voice has its own), and «delete k+1» in «structure».
"""

from __future__ import annotations

from fractions import Fraction

VOICES = ("soprano", "alto", "tenor", "bass")
SIGNS = ("repeat_start", "repeat_end", "barline", "volta", "segno", "coda", "to_coda", "fine", "jump", "multirest")


def _f(x) -> Fraction:
    return Fraction(str(x))


def _notes(evs: list) -> list:
    return [e for e in evs if e.get("pitch")]


def sound_end(evs: list) -> Fraction:
    """Where the last sung note of the measure ends (0 = nothing sung)."""
    return max((_f(e["offset"]) + _f(e["duration"]) for e in _notes(evs)), default=Fraction(0))


def sound_start(evs: list, length: Fraction) -> Fraction:
    """Where the first sung note starts (the measure's length = nothing sung)."""
    return min((_f(e["offset"]) for e in _notes(evs)), default=length)


def _lines(m: dict) -> set:
    return {n for n, syls in (m.get("words") or {}).items() if syls}


def _section(measures: list, k: int, step: int) -> set:
    """The lyric lines of measure k, or of the nearest measure with words in that direction."""
    while 0 <= k < len(measures):
        lines = _lines(measures[k])
        if lines:
            return lines
        k += step
    return set()


def _signed(marks: dict) -> bool:
    return any(marks.get(s) for s in SIGNS)


def fits(a: dict, b: dict) -> bool:
    """Measure b's singing fits in measure a's silence, in every voice."""
    length = _f(a["bar_length"])
    if a.get("pickup") or b.get("pickup") or _f(a["duration"]) != length or _f(b["duration"]) != length:
        return False
    if a["time"] != b["time"] or a["key"] != b["key"] or _f(b["bar_length"]) != length:
        return False
    sung = False
    for v in VOICES:
        ea, eb = a["voices"].get(v, []), b["voices"].get(v, [])
        if any(e.get("tie") in ("start", "continue") for e in _notes(ea)):
            return False
        if sound_end(ea) > sound_start(eb, length):
            return False
        sung = sung or bool(_notes(ea) or _notes(eb))
    return sung


def candidates(measures: list, marks: dict | None = None) -> list[dict]:
    """Every measure k that can take in measure k+1: [{index, label, next_label, free}]."""
    marks = marks or {}
    out = []
    for k in range(len(measures) - 1):
        a, b = measures[k], measures[k + 1]
        if not fits(a, b):
            continue
        if _signed(marks.get(a["index"], {}) or {}) or _signed(marks.get(b["index"], {}) or {}):
            continue
        if _section(measures, k, -1) != _section(measures, k + 1, 1):   # chorus ↔ verse
            continue
        length = _f(a["bar_length"])
        free = min(sound_start(b["voices"].get(v, []), length) - sound_end(a["voices"].get(v, [])) for v in VOICES)
        out.append({"index": a["index"], "label": a["label"], "next_label": b["label"], "free": str(free)})
    return out


def merged_voice(ea: list, eb: list, length: Fraction) -> list:
    """Rows [onset, duration, pitch|null, tie, slur] of the joined measure (the «rhythm» format)."""
    end, start = sound_end(ea), sound_start(eb, length)
    rows = []
    for e in ea:
        off = _f(e["offset"])
        if e.get("pitch") and off < end:
            rows.append([str(off), str(_f(e["duration"])), e["pitch"], e.get("tie"), bool(e.get("slur"))])
    if start > end:
        rows.append([str(end), str(start - end), None, None, False])
    for e in eb:
        off = _f(e["offset"])
        if off >= start and (e.get("pitch") or off + _f(e["duration"]) > start):
            rows.append([str(off), str(_f(e["duration"])), e.get("pitch"), e.get("tie") if e.get("pitch") else None,
                         bool(e.get("slur")) if e.get("pitch") else False])
    # rests before the first note of b were left out: fill what is missing with one rest
    rows.sort(key=lambda r: Fraction(r[0]))
    out, at = [], Fraction(0)
    for r in rows:
        on = Fraction(r[0])
        if on > at:
            out.append([str(at), str(on - at), None, None, False])
        if on < at:
            continue
        out.append(r)
        at = on + Fraction(r[1])
    if at < length:
        out.append([str(at), str(length - at), None, None, False])
    return out


def _typed(lines: dict, start: Fraction | None = None, end: Fraction | None = None) -> dict:
    out = {}
    for n, syls in (lines or {}).items():
        for off, text, role in syls:
            o = _f(off)
            if (start is not None and o < start) or (end is not None and o >= end):
                continue
            out.setdefault(str(n), {})[str(o)] = {"text": text, "dash": role in ("begin", "middle")}
    return out


def _merge_typed(x: dict, y: dict) -> dict:
    out = {n: dict(v) for n, v in x.items()}
    for n, v in y.items():
        out.setdefault(n, {}).update(v)
    return out


def join(a: dict, b: dict) -> dict:
    """The corrections for measure a after taking in b: {rhythm, lyrics, voice_lyrics} and the
    joined measure (for further joins with the measure before)."""
    length = _f(a["bar_length"])
    rhythm = {v: merged_voice(a["voices"].get(v, []), b["voices"].get(v, []), length) for v in VOICES}
    lead = a.get("lyric_voice") or "soprano"
    ends = {v: sound_end(a["voices"].get(v, [])) for v in VOICES}
    starts = {v: sound_start(b["voices"].get(v, []), length) for v in VOICES}
    lyrics = _merge_typed(_typed(a.get("words"), end=ends[lead]), _typed(b.get("words"), start=starts[lead]))
    own = {}
    if a.get("own_words") or b.get("own_words"):
        for v in VOICES:
            w = _merge_typed(_typed((a.get("vwords") or {}).get(v), end=ends[v]),
                             _typed((b.get("vwords") or {}).get(v), start=starts[v]))
            if w and v != lead:
                own[v] = w
    joined = dict(a)
    joined["voices"] = {v: [{"offset": r[0], "duration": r[1], "pitch": r[2], "tie": r[3], "slur": r[4]}
                            for r in rows] for v, rows in rhythm.items()}
    words = {}
    for n, notes in lyrics.items():
        words[n] = [[off, val["text"], "middle" if val["dash"] else "end"] for off, val in notes.items()]
    joined["words"] = words
    joined["vwords"] = {v: {n: [[off, val["text"], "middle" if val["dash"] else "end"] for off, val in notes.items()]
                            for n, notes in own.get(v, {}).items()} for v in VOICES}
    joined["own_words"] = bool(own)
    return {"rhythm": rhythm, "lyrics": lyrics, "voice_lyrics": own, "measure": joined}
