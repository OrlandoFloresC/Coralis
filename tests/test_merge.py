"""Joining Audiveris movements: one written with <divisions>0</divisions>, and one with fewer parts."""
from music21 import clef, note, stream

from omr_coral.model.merge import merge_pages


def _score(path, parts, rest_only=False):
    sc = stream.Score()
    for k in range(parts):
        p = stream.Part()
        m = stream.Measure(number=1)
        m.append(clef.TrebleClef() if k < 2 else clef.BassClef())
        if rest_only:
            r = note.Rest(quarterLength=4)
            r.fullMeasure = True
            m.append(r)
        else:
            m.append(note.Note("C4", quarterLength=4))
        p.append(m)
        sc.append(p)
    sc.write("musicxml", fp=str(path))
    return path


def test_merge_fills_missing_parts_and_survives_zero_divisions(tmp_path):
    a = _score(tmp_path / "a.musicxml", 4)
    b = _score(tmp_path / "b.musicxml", 1, rest_only=True)
    text = b.read_text(encoding="utf-8")
    b.write_text(text.replace("<divisions>10080</divisions>", "<divisions>0</divisions>")
                 .replace("<divisions>1</divisions>", "<divisions>0</divisions>"), encoding="utf-8")
    assert "<divisions>0</divisions>" in b.read_text(encoding="utf-8")
    out, warnings = merge_pages([a, b], tmp_path / "joined")
    from music21 import converter

    s = converter.parse(str(out))
    for part in s.parts:
        ms = list(part.getElementsByClass(stream.Measure))
        assert len(ms) == 2
        assert ms[1].notesAndRests and all(x.isRest for x in ms[1].notesAndRests)
