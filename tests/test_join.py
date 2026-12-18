from fractions import Fraction

from omr_coral.model.join import candidates, join, merged_voice


def _m(i, notes, words=None, lines=None):
    """A 4/4 measure: notes = [(offset, duration, pitch)], rests fill the rest."""
    evs, at = [], Fraction(0)
    for off, dur, p in notes:
        off, dur = Fraction(off), Fraction(dur)
        if off > at:
            evs.append({"offset": str(at), "duration": str(off - at), "pitch": None, "tie": None, "slur": False})
        evs.append({"offset": str(off), "duration": str(dur), "pitch": p, "tie": None, "slur": False})
        at = off + dur
    if at < 4:
        evs.append({"offset": str(at), "duration": str(4 - at), "pitch": None, "tie": None, "slur": False})
    rest = [{"offset": "0", "duration": "4", "pitch": None, "tie": None, "slur": False}]
    w = {str(n): [[str(o), t, "single"] for o, t in ws] for n, ws in (lines or {"1": words or []}).items()}
    return {"index": i, "label": str(i + 1), "time": [4, 4], "key": 0, "pickup": False, "bar_length": "4",
            "duration": "4", "lyric_voice": "soprano", "words": w,
            "voices": {"soprano": evs, "alto": evs, "tenor": rest, "bass": rest}}


def test_singing_that_fits_in_the_silence_before_joins():
    a = _m(0, [(0, 1, "C5")], [(0, "soy")])
    b = _m(1, [(2, 1, "G5"), (3, 1, "D5")], [(2, "mol"), (3, "de")])
    assert [c["index"] for c in candidates([a, b])] == [0]
    j = join(a, b)
    assert [(r[0], r[2]) for r in j["rhythm"]["soprano"]] == [("0", "C5"), ("1", None), ("2", "G5"), ("3", "D5")]
    assert set(j["lyrics"]["1"]) == {"0", "2", "3"}


def test_no_join_when_notes_would_overlap():
    a = _m(0, [(0, 3, "C5")])
    b = _m(1, [(2, 1, "G5")])
    assert candidates([a, b]) == []


def test_never_between_verse_and_chorus():
    verse = _m(0, [(0, 1, "C5")], lines={"1": [(0, "a")], "2": [(0, "b")]})
    chorus = _m(1, [(2, 1, "G5")], lines={"1": [(2, "co")]})
    assert candidates([verse, chorus]) == []
    signed = _m(1, [(2, 1, "G5")], lines={"1": [(2, "x")], "2": [(2, "y")]})
    assert len(candidates([verse, signed])) == 1
    assert candidates([verse, signed], {1: {"repeat_start": True}}) == []


def test_merged_voice_fills_the_measure():
    rows = merged_voice(_m(0, [(0, 1, "C5")])["voices"]["soprano"], _m(1, [(3, 1, "D5")])["voices"]["soprano"], Fraction(4))
    assert sum(Fraction(r[1]) for r in rows) == 4
