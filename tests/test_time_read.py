"""A reading with no time signature written anywhere (Audiveris sometimes) must not vote 4/4."""
from music21 import clef, meter, note, stream

from omr_coral.model.score import build_choral_score


def _two_staves(path, with_time):
    sc = stream.Score()
    for c, p in ((clef.TrebleClef(), "C5"), (clef.BassClef(), "C3")):
        part = stream.Part()
        for i in range(2):
            m = stream.Measure(number=i + 1)
            if i == 0:
                m.append(c)
                if with_time:
                    m.append(meter.TimeSignature("6/8"))
            m.append(note.Note(p, quarterLength=1.5))
            m.append(note.Note(p, quarterLength=1.5))
            part.append(m)
        sc.append(part)
    sc.write("musicxml", fp=str(path))
    return path


def test_time_read_flag(tmp_path):
    assert build_choral_score(_two_staves(tmp_path / "a.musicxml", True)).time_read
    assert not build_choral_score(_two_staves(tmp_path / "b.musicxml", False)).time_read
