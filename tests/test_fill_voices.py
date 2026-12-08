from fractions import Fraction

import pytest

from omr_coral.model import fill_voices as FV
from omr_coral.model.score import VOICES, Event, build_choral_score


@pytest.fixture(scope="module")
def chorale(tmp_path_factory):
    from music21 import corpus

    src = tmp_path_factory.mktemp("bach") / "bwv269.musicxml"
    corpus.parse("bach/bwv269").write("musicxml", fp=str(src))
    return src


def _blank(cs, voices):
    for m in cs.measures:
        length = sum((e.duration for e in m.voices["soprano"]), start=Fraction(0)) or m.bar_length
        for v in voices:
            m.voices[v] = [Event(Fraction(0), length)]


def _sounding(cs, t):
    data = FV.timeline(cs)
    return {v: (n["midi"] if (n := FV.at(data["voices"][v], t)) else None) for v in VOICES}


@pytest.mark.parametrize("fill", [["alto", "tenor", "bass"], ["tenor", "bass"], ["bass"]])
def test_complete_fills_every_measure_without_crossing(chorale, fill):
    cs = build_choral_score(chorale)
    _blank(cs, fill)
    out = FV.complete(cs, fill)
    assert out["chords"]
    for m in cs.measures:
        sop = sum((e.duration for e in m.voices["soprano"]), start=Fraction(0))
        for v in fill:
            assert sum((e.duration for e in m.voices[v]), start=Fraction(0)) == sop
            assert any(not e.is_rest for e in m.voices[v]) or all(e.is_rest for e in m.voices["soprano"])
    data = FV.timeline(cs)
    for n in data["voices"]["soprano"]:
        p = _sounding(cs, n["start"])
        if all(p.values()):
            assert p["soprano"] >= p["alto"] >= p["tenor"] >= p["bass"]
    # the last chord is the tonic with its root in the bass
    last = out["chords"][-1]
    assert last["root"] == last["tonic"] and data["voices"]["bass"][-1]["midi"] % 12 == last["root"]


def test_the_new_voices_can_be_written(chorale, tmp_path):
    from omr_coral.config import load_config
    from omr_coral.model.export import to_music21

    cs = build_choral_score(chorale)
    _blank(cs, ["alto", "tenor", "bass"])
    FV.complete(cs, ["alto", "tenor", "bass"])
    to_music21(cs, load_config()).write("musicxml", fp=str(tmp_path / "x.musicxml"))
    again = build_choral_score(tmp_path / "x.musicxml")
    assert len(again.measures) == len(cs.measures)


def test_spelling_follows_the_chord():
    a_major = {"root": 9, "quality": "M"}
    assert FV.spell(61, a_major, -1)[2] == "C#4"          # the third of A in F major: C♯, not D♭
    assert FV.spell(70, {"root": 10, "quality": "M"}, -1)[2] == "B-4"
    assert FV.spell(66, {"root": 2, "quality": "7"}, 0)[2] == "F#4"


def test_minor_by_the_written_bass_and_by_the_tune():
    ms = [{"key": -1, "start": 0, "length": 4, "time": (4, 4), "silent": False, "index": 0}]
    tune = [{"start": 0, "dur": 1, "midi": 62}, {"start": 1, "dur": 1, "midi": 65}, {"start": 2, "dur": 1, "midi": 61},
            {"start": 3, "dur": 1, "midi": 62}]
    assert FV.is_minor({"measures": ms}, tune)
    assert not FV.is_minor({"measures": ms}, tune, {"bass": [{"start": 3, "dur": 1, "midi": 41}]})
