"""The user's answers in the review: signs the engines missed or misread.

Saved in <run>/correcciones.json, separate from the readings, and applied after the vote,
so re-validating never loses them:

    {"marks": {"22": {"jump": "D.S. al Coda"}, "1": {"segno": true}, "0": {"multirest": 10}}}

Keys are measure indices of the voted score (0-based); each entry overrides only the
fields it names (false / null removes a sign the engines saw by mistake).
"""

from __future__ import annotations

import json
from dataclasses import fields
from fractions import Fraction
from pathlib import Path

from .issues import Issue
from .score import VOICES, ChoralScore, Event, Marks

FILE = "correcciones.json"
EDITABLE = ("segno", "coda", "to_coda", "fine", "jump", "repeat_start", "repeat_end", "volta", "volta_to",
            "multirest", "barline")
JUMPS = ("D.S. al Coda", "D.S. al Fine", "D.S.", "D.C. al Coda", "D.C. al Fine", "D.C.")


def load(run_dir: Path) -> dict:
    p = run_dir / FILE
    if not p.exists():
        return {"marks": {}}
    try:
        data = json.loads(p.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {"marks": {}}
    data.setdefault("marks", {})
    return data


def save(run_dir: Path, data: dict) -> None:
    """Written to a temporary file and swapped in: a crash or a reader at the same time never sees half a file."""
    import os

    path = run_dir / FILE
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")
    os.replace(tmp, path)


def _clean(field: str, value):
    if field in ("volta", "volta_to", "multirest"):
        try:
            n = int(value)
        except (TypeError, ValueError):
            return None
        return n if n >= (2 if field == "multirest" else 1) else None
    if field == "jump":
        return value if value in JUMPS else None
    if field == "barline":
        return value if value in ("double", "final") else None
    return bool(value)


def apply(cs: ChoralScore, data: dict) -> list[Issue]:
    """Apply the saved answers to the voted score. Returns info issues describing them."""
    issues = []
    by_index = {m.index: m for m in cs.measures}
    changed_pickup = False
    for key, fields_ in (data.get("marks") or {}).items():
        try:
            m = by_index[int(key)]
        except (KeyError, ValueError):
            continue
        for field, value in fields_.items():
            if field in EDITABLE:
                setattr(m.marks, field, _clean(field, value))
        if m.marks.volta is None or (m.marks.volta_to or 0) <= m.marks.volta:
            m.marks.volta_to = None  # "1.ª a 1.ª vez" is just the 1st
        if m.marks.repeat_end:
            m.marks.barline = None
        if m.marks.multirest:
            # a silence of several measures: every voice rests, the whole bar
            m.voices = {v: [Event(Fraction(0), m.bar_length)] for v in VOICES}
            if m.pickup:
                m.pickup, changed_pickup = False, True
            m.duration = m.bar_length
        issues.append(Issue("estructura", "info", f"Compás {m.label}: signos corregidos a mano.", m.index))
    if changed_pickup:
        for m in cs.measures:
            m.number = m.index + 1
    return issues


def marks_json(marks: Marks) -> dict:
    out = {}
    for f in fields(Marks):
        v = getattr(marks, f.name)
        if f.name in ("dynamics", "wedges"):
            v = [[g, float(off), x] for g, off, x in v]
        out[f.name] = v
    return out


# --------------------------------------------------------------------------- note versions
#
#   {"voices": {"12": {"alto": "<version key>"}}}
#
# A version is identified by its notes (offset, pitch, duration, tie), so the answer stays
# valid when the result is rebuilt from the same readings.


def version_key(events) -> str:
    return json.dumps([[str(e.offset), e.pitch, str(e.duration), e.tie] for e in events if not e.filled])


def apply_voices(cs: ChoralScore, data: dict) -> set[int]:
    """Put the chosen versions in place. Returns the measures the user decided."""
    from ..synthesis.refine import _move_lyrics

    decided = set()
    by_index = {m.index: m for m in cs.measures}
    for key, choice in (data.get("voices") or {}).items():
        try:
            m = by_index[int(key)]
        except (KeyError, ValueError):
            continue
        for v, wanted in choice.items():
            alts = m.alternatives.get(v, [])
            alt = next((a for a in alts if version_key(a["events"]) == wanted), None)
            if alt is None:
                continue  # the readings changed: that version no longer exists
            m.voices[v] = _move_lyrics(m.voices.get(v, []), alt["events"])
            for a in alts:
                a["chosen"] = a is alt
            decided.add(m.index)
    return decided


# --------------------------------------------------------------------------- notes fixed by hand
#
#   {"edits": {"12": {"alto": {"3/2": "B-4", "2": {"pitch": "C5", "tie": true, "slur": false}}}}}
#
# "slur": a slur from this note to the next one (notes of different pitch sung on one syllable).
#
# The pitch the user gave to the note that starts at that offset (in quarter notes) of that
# voice, and optionally whether it is tied to the next note (a tie the engines missed, or one
# they invented). The rhythm is the one of the version in place; a note tied into the next
# measure takes its continuation along.

_PITCH = __import__("re").compile(r"^[A-G](#{1,2}|-{1,2})?\d$")


def apply_edits(cs: ChoralScore, data: dict) -> set[int]:
    """Put the pitches fixed by hand in place. Returns the measures edited."""
    from music21 import pitch as m21pitch

    edited = set()
    ms = cs.measures
    by_index = {m.index: k for k, m in enumerate(ms)}
    for key, per_voice in (data.get("edits") or {}).items():
        try:
            k = by_index[int(key)]
        except (KeyError, ValueError):
            continue
        m = ms[k]
        for v, notes in (per_voice or {}).items():
            for off, value in (notes or {}).items():
                name, tie = (value.get("pitch"), value.get("tie")) if isinstance(value, dict) else (value, None)
                slur = value.get("slur") if isinstance(value, dict) else None
                if not isinstance(name, str) or not _PITCH.match(name):
                    continue
                try:
                    offset = Fraction(off)
                except (ValueError, ZeroDivisionError):
                    continue
                e = next((e for e in m.voices.get(v, []) if e.offset == offset and not e.is_rest), None)
                if e is None:
                    continue  # the rhythm changed since: that note is gone
                old = e.pitch
                _set_pitch(e, m21pitch.Pitch(name))
                edited.add(m.index)
                # a note tied across the barline: its continuation sounds the same
                j, cur = k, e
                while cur.tie in ("start", "continue") and j + 1 < len(ms):
                    j += 1
                    nxt = next((x for x in ms[j].voices.get(v, []) if not x.is_rest), None)
                    if nxt is None or nxt.offset != 0 or nxt.pitch != old or nxt.tie not in ("stop", "continue"):
                        break
                    _set_pitch(nxt, m21pitch.Pitch(name))
                    cur = nxt
                if isinstance(tie, bool):
                    _set_tie(ms, k, v, e, tie)
                if isinstance(slur, bool):
                    nxt = _next_note(ms, k, v, e)
                    if nxt is not None:
                        nxt.slur_cont = slur
                        if slur:
                            nxt.lyrics = {}  # sung on this note's syllable (a melisma)
    return edited


def _next_note(ms, k: int, v: str, e: Event):
    """The note right after e in this voice: later in the measure, or opening the next one."""
    later = [x for x in ms[k].voices.get(v, []) if x.offset > e.offset]
    if later:
        return later[0] if not later[0].is_rest else None
    if k + 1 < len(ms):
        first = next(iter(ms[k + 1].voices.get(v, [])), None)
        if first is not None and first.offset == 0 and not first.is_rest:
            return first
    return None


def _set_tie(ms, k: int, v: str, e: Event, tied: bool) -> None:
    """Tie e to the next note (only to the same pitch: a tie joins one sound) or untie it."""
    has = e.tie in ("start", "continue")
    if tied == has:
        return
    nxt = _next_note(ms, k, v, e)
    if tied:
        if nxt is None or nxt.pitch != e.pitch:
            return
        e.tie = "continue" if e.tie == "stop" else "start"
        nxt.tie = "continue" if nxt.tie == "start" else "stop"
        nxt.lyrics = {}  # a tied note is not sung again: no syllable of its own
    else:
        e.tie = "stop" if e.tie == "continue" else None
        if nxt is not None and nxt.tie in ("stop", "continue"):
            nxt.tie = "start" if nxt.tie == "continue" else None


def _set_pitch(e: Event, p) -> None:
    e.pitch = p.nameWithOctave
    e.midi = int(p.midi)
    e.step = p.step
    e.alter = float(p.accidental.alter) if p.accidental else 0.0


# --------------------------------------------------------------------------- words typed note by note
#
#   {"lyrics": {"12": {"1": {"0": {"text": "Sal", "dash": true}, "1": {"text": "va", "dash": true}}}}}
#
# For a measure and a stanza (lyric line): the syllable on each note of the voice that carries
# the words, by onset; "dash" = a hyphen follows (the word goes on). A measure given here gets
# exactly these syllables in that line (an empty text = no syllable: a melisma).


def apply_lyrics(cs: ChoralScore, data: dict) -> set[int]:
    from .score import lyric_voice

    done = set()
    by_index = {m.index: k for k, m in enumerate(cs.measures)}
    for key, lines in (data.get("lyrics") or {}).items():
        try:
            k = by_index[int(key)]
        except (KeyError, ValueError):
            continue
        m = cs.measures[k]
        lead = lyric_voice(m)
        for line, notes in (lines or {}).items():
            try:
                n = int(line)
            except ValueError:
                continue
            for evs in m.voices.values():  # this line, in this measure, is what the user typed
                for e in evs:
                    e.lyrics.pop(n, None)
            for off, val in (notes or {}).items():
                try:
                    offset = Fraction(off)
                except (ValueError, ZeroDivisionError):
                    continue
                text = str((val or {}).get("text", "")).strip()
                e = next((x for x in m.voices.get(lead, []) if x.offset == offset and x.is_attack), None)
                if e is None or not text:
                    continue
                e.lyrics[n] = (text, "dash" if (val or {}).get("dash") else "nodash")
            done.add(m.index)
    if done:
        _syllabic(cs)
    return done


def _syllabic(cs: ChoralScore) -> None:
    """Turn the typed «dash / no dash» into MusicXML syllabic (begin, middle, end, single), and
    fix the syllable that follows a typed measure (it may now start or continue a word)."""
    from .score import lyric_voice

    lines = {n for m in cs.measures for evs in m.voices.values() for e in evs for n in e.lyrics}
    for n in lines:
        prev_dash = False
        for m in cs.measures:
            for e in m.voices.get(lyric_voice(m), []):
                if n not in e.lyrics:
                    continue
                text, syl = e.lyrics[n]
                if syl in ("dash", "nodash"):
                    dash = syl == "dash"
                else:
                    dash = syl in ("begin", "middle")
                new = ("middle" if dash else "end") if prev_dash else ("begin" if dash else "single")
                e.lyrics[n] = (text, new)
                prev_dash = dash


# --------------------------------------------------------------------------- rhythm fixed by hand
#
#   {"rhythm": {"3": {"alto": [["0", "1", "C4", null, false], ["1", "1/2", null, null, false], ...]}}}
#
# The whole voice in that measure as the user left it: [onset, duration, pitch (null = rest),
# tie, slur] in quarter notes. Applied after the version chosen and before the pitch fixes.


def apply_rhythm(cs: ChoralScore, data: dict) -> set[int]:
    from music21 import pitch as m21pitch

    from ..synthesis.refine import _move_lyrics

    done = set()
    by_index = {m.index: m for m in cs.measures}
    for key, per_voice in (data.get("rhythm") or {}).items():
        try:
            m = by_index[int(key)]
        except (KeyError, ValueError):
            continue
        for v, rows in (per_voice or {}).items():
            events = []
            try:
                for off, dur, name, tie, slur in rows:
                    e = Event(Fraction(off), Fraction(dur))
                    if name:
                        if not _PITCH.match(name):
                            raise ValueError(name)
                        _set_pitch(e, m21pitch.Pitch(name))
                        e.tie = tie if tie in ("start", "stop", "continue") else None
                        e.slur_cont = bool(slur)
                    events.append(e)
            except (ValueError, TypeError, ZeroDivisionError):
                continue  # a damaged entry: keep the notes as they are
            events.sort(key=lambda e: e.offset)
            total = sum(e.duration for e in events)
            # a measure must stay full; an upbeat (pickup) may get shorter: its length is what is sung
            if not events or (total != m.duration and total != m.bar_length and not (m.pickup and 0 < total < m.duration)):
                continue
            m.voices[v] = _move_lyrics(m.voices.get(v, []), events)
            done.add(m.index)
        if m.pickup and m.index in done:
            for v, d in _fit_pickup(m).items():
                _shift_words(data, m.index, v, d, lead=v == _lead(m))
    return done


def _lead(m) -> str:
    from .score import lyric_voice

    return lyric_voice(m)


def _shift_words(data: dict, index: int, v: str, d: Fraction, lead: bool) -> None:
    """Words typed for notes that moved earlier by d: they follow their notes (in memory only)."""
    def moved(notes: dict) -> dict:
        out = {}
        for off, val in notes.items():
            try:
                out[str(Fraction(off) - d)] = val
            except (ValueError, ZeroDivisionError):
                out[off] = val
        return out

    own = ((data.get("voice_lyrics") or {}).get(str(index)) or {}).get(v)
    if own:
        for line in list(own):
            own[line] = moved(own[line])
    if lead:
        typed = (data.get("lyrics") or {}).get(str(index))
        for line in list(typed or {}):
            typed[line] = moved(typed[line])


def _fit_pickup(m) -> dict:
    """The upbeat: every voice ends at the barline. A silence in front of some voices that makes
    them end later than the others is not printed («El camino es escabroso»: an alto misread with
    an extra eighth, the note deleted, a silence left in front): it goes, when that makes them all
    end together. Then the upbeat lasts what is sung. Returns {voice: how much it moved earlier}."""
    def end(evs):
        return max((e.end for e in evs if not e.filled and not e.is_rest), default=Fraction(0))

    def lead_rest(evs):
        r = Fraction(0)
        for e in evs:
            if not e.is_rest:
                break
            r += e.duration
        return r

    singing = {v: evs for v, evs in m.voices.items() if any(not e.is_rest for e in evs)}
    shifts = {}
    if singing:
        trimmed = {v: end(evs) - lead_rest(evs) for v, evs in singing.items()}
        if len(set(trimmed.values())) == 1 and len({end(evs) for evs in singing.values()}) > 1:
            for v, evs in singing.items():
                d = lead_rest(evs)
                if d:
                    kept = [e for e in evs if e.offset >= d]
                    for e in kept:
                        e.offset -= d
                    m.voices[v] = kept
                    shifts[v] = d
    ends = [max((e.end for e in evs if not e.filled), default=Fraction(0)) for evs in m.voices.values()
            if any(not e.is_rest for e in evs)]
    if not ends:
        return shifts
    m.duration = max(ends)
    for v, evs in m.voices.items():
        m.voices[v] = [e for e in evs if e.offset < m.duration]
        if m.voices[v] and m.voices[v][-1].end > m.duration:
            m.voices[v][-1].duration = m.duration - m.voices[v][-1].offset
    return shifts


# --------------------------------------------------------------------------- words of one voice
#
#   {"voice_lyrics": {"12": {"bass": {"1": {"0": {"text": "cui", "dash": true}, ...}}}}}
#
# A voice that sings other words than the voice carrying them (the men answering): its own
# syllables in that measure and stanza. The measure is marked own_words, so that every voice
# keeps its own words when the stanzas are written out; the others still copy the melody's.


def apply_voice_lyrics(cs: ChoralScore, data: dict) -> set[int]:
    done = set()
    by_index = {m.index: m for m in cs.measures}
    touched: set[tuple[str, int]] = set()
    for key, per_voice in (data.get("voice_lyrics") or {}).items():
        try:
            m = by_index[int(key)]
        except (KeyError, ValueError):
            continue
        for v, lines in (per_voice or {}).items():
            if v not in m.voices:
                continue
            for line, notes in (lines or {}).items():
                try:
                    n = int(line)
                except ValueError:
                    continue
                for e in m.voices[v]:
                    e.lyrics.pop(n, None)
                for off, val in (notes or {}).items():
                    try:
                        offset = Fraction(off)
                    except (ValueError, ZeroDivisionError):
                        continue
                    text = str((val or {}).get("text", "")).strip()
                    e = next((x for x in m.voices[v] if x.offset == offset and x.is_attack), None)
                    if e is not None and text:
                        e.lyrics[n] = (text, "dash" if (val or {}).get("dash") else "nodash")
                touched.add((v, n))
            m.own_words = True
            done.add(m.index)
    for v, n in touched:
        _syllabic_voice(cs, v, n)
    return done


def _syllabic_voice(cs: ChoralScore, v: str, n: int) -> None:
    prev_dash = False
    for m in cs.measures:
        for e in m.voices.get(v, []):
            if n not in e.lyrics:
                continue
            text, syl = e.lyrics[n]
            dash = syl == "dash" if syl in ("dash", "nodash") else syl in ("begin", "middle")
            e.lyrics[n] = (text, ("middle" if dash else "end") if prev_dash else ("begin" if dash else "single"))
            prev_dash = dash
