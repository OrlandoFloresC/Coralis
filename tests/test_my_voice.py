"""«Para mi voz»: what a singer can sing (by range), the second voice, chord names and the guitar sheet."""

from omr_coral.my_voice import (RANGES, capo_for, chord_name, chord_sheet, options, second_under)
from omr_coral.accompaniment import harmony


def _hymn():
    """One stanza in C, 4/4, a chord per measure (I IV V I), with words on the soprano."""
    chords = [(72, 64, 55, 48), (72, 65, 57, 53), (71, 62, 55, 43), (72, 64, 55, 48)]
    texts = [("Can", "begin"), ("ta", "end"), ("mos", "single"), ("hoy.", "single")]
    measures, voices = [], {v: [] for v in ("soprano", "alto", "tenor", "bass")}
    words = []
    for i, ch in enumerate(chords):
        t = 4.0 * i
        measures.append({"start": t, "length": 4.0, "time": [4, 4], "number": i + 1, "silent": False, "key": 0})
        for v, m in zip(voices, ch):
            voices[v].append({"start": t, "dur": 4.0, "midi": m})
        words.append({"start": t, "text": texts[i][0], "syl": texts[i][1]})
    return {"ok": True, "title": "Prueba", "tempo": None, "measures": measures, "key": 0, "stanzas": [0],
            "voices": [{"id": v, "name": v, "notes": ns, "words": words if v == "soprano" else []}
                       for v, ns in voices.items()]}


def test_options_for_a_bass_prefer_low_parts():
    opts = options(_hymn(), *RANGES["bass"][1:])
    ids = [o["id"] for o in opts]
    assert opts[0]["best"] and opts[0]["fit"] >= 0.95
    assert "octava" in ids and "segunda" in ids and "decima" in ids
    assert ids.index("octava") < ids.index("melodia")
    best = {o["id"] for o in opts if o["best"]}
    assert "melodia" not in best


def test_options_for_a_soprano_keep_the_tune():
    opts = options(_hymn(), *RANGES["soprano"][1:])
    assert opts[0]["id"] == "melodia"


def test_tune_in_another_key_when_nothing_fits():
    opts = options(_hymn(), 40, 52)   # a very low voice: neither the tune nor its octave fits
    tono = [o for o in opts if o["id"] == "tono"]
    assert tono and tono[0]["fit"] >= 0.95 and tono[0]["shift"] != 0


def test_second_voice_is_a_chord_tone_under_the_tune():
    data = _hymn()
    mel = data["voices"][0]["notes"]
    second = second_under(data, mel, harmony(data))
    for n, s in zip(mel, second):
        assert 3 <= n["midi"] - s["midi"] <= 9


def test_chord_names():
    assert chord_name(0, "M", None, False) == "Do"
    assert chord_name(2, "m7", None, False, "en") == "Dm7"
    assert chord_name(7, "7", 11, False) == "Sol7/Si"
    assert chord_name(7, "7", 11, False, simple=True) == "Sol"
    assert chord_name(10, "dim", None, False, simple=True) == "Fa♯"   # A♯° stands for F♯
    assert chord_name(10, "M", None, True) == "Si♭"


def test_capo():
    assert capo_for(5, False) == (1, 4)     # F → capo 1, E shapes
    assert capo_for(0, False) == (0, 0)
    assert capo_for(0, True)[0] == 3        # C minor → capo 3, A minor shapes


def test_chord_sheet():
    sheet = chord_sheet(_hymn(), simple=True, capo=False)
    lines = sheet["text"].splitlines()
    assert lines[0] == "Tono: Do"
    chords = next(l for l in lines if l.startswith("Do"))
    assert chords.split() == ["Do", "Fa", "Sol", "Do"]
    up = chord_sheet(_hymn(), simple=True, capo=False, shift=2)
    assert up["key"] == "Re"


def test_range_of():
    from omr_coral.my_voice import range_of
    assert range_of("bass") == (41, 60)
    assert range_of("43-62") == range_of("62-43") == (43, 62)
    assert range_of("50-52") == (41, 60)   # too narrow: the default


def test_part_score_has_chords_and_words(tmp_path):
    from omr_coral.my_voice import part_score
    data = _hymn()
    o = next(x for x in options(data, *RANGES["bass"][1:]) if x["id"] == "octava")
    out = tmp_path / "mine.musicxml"
    part_score(data, o, semitones=2, simple=True).write("musicxml", fp=str(out))
    xml = out.read_text(encoding="utf-8")
    assert xml.count("<harmony") == 4 and "<lyric" in xml
    assert "<root-step>D</root-step>" in xml   # C + 2 semitones


def test_second_voice_moves_smoothly():
    data = _hymn()
    second = second_under(data, data["voices"][0]["notes"])
    assert all(abs(a["midi"] - b["midi"]) <= 5 for a, b in zip(second, second[1:]))


def test_support_track_leaves_the_guitar_room():
    from omr_coral.gui.app import _support_only
    out = {"accomp": {}, "voices": [
        {"id": "soprano", "notes": [{"midi": 67}]},
        {"id": "piano", "notes": [{"midi": m} for m in (40, 48, 55, 60, 64, 72)]},
        {"id": "strings", "inst": "strings", "notes": [{"midi": m} for m in (45, 57, 64, 69, 76)]}]}
    _support_only(out)
    v = {x["id"]: [n["midi"] for n in x["notes"]] for x in out["voices"]}
    assert v["piano"] == [40, 48]
    assert v["strings"] == [45, 69, 76]
    assert v["soprano"] == [67] and out["accomp"]["support"]


def test_guitar_plays_the_sheet_chords():
    from omr_coral.my_voice import guitar_part
    d = _hymn()
    notes = guitar_part(d, simple=True)
    assert notes
    lows = [n for n in notes if n["midi"] < 52]
    highs = [n for n in notes if n["midi"] >= 52]
    assert lows and highs
    assert all(40 <= n["midi"] <= 51 for n in lows)
    assert all(52 <= n["midi"] <= 76 for n in highs)
    assert all(n["dur"] > 0 for n in notes)
    end = d["measures"][-1]["start"] + d["measures"][-1]["length"]
    assert max(n["start"] for n in notes) < end


def test_group_shares_the_parts_out():
    from omr_coral.my_voice import RANGES, group_plans
    d = _hymn()
    plans = group_plans(d, [RANGES["bass"][1:], RANGES["soprano"][1:]])
    assert plans
    best = plans[0]
    roles = [x["role"] for x in best["parts"]]
    assert "melodia" in roles and len(set(roles)) == 2      # someone sings the tune; not the same line twice
    by = {x["singer"]: x for x in best["parts"]}
    assert by[1]["role"] == "melodia"                       # the soprano, not the bass, sings the tune
    assert all(x["fit"] >= 0.9 for x in best["parts"])
    assert all(n["midi"] <= RANGES["bass"][2] for n in by[0]["notes"])
    # several plans are different sharings, never the same one twice
    picks = [tuple(x["role"] for x in p["parts"]) for p in plans]
    assert len(picks) == len(set(picks))


def test_group_of_one_too_many_is_empty():
    from omr_coral.my_voice import RANGES, group_lines, group_plans
    d = _hymn()
    n = len(group_lines(d))
    assert group_plans(d, [RANGES["bass"][1:]] * (n + 1)) == [] or n >= 4


def test_group_score_a_staff_per_singer():
    from music21 import harmony
    from omr_coral.my_voice import RANGES, group_plans, group_score
    d = _hymn()
    plan = group_plans(d, [RANGES["bass"][1:], RANGES["soprano"][1:]])[0]
    score = group_score(d, plan, ["Eli", "Ana"], semitones=2, simple=True)
    parts = list(score.parts)
    assert [p.partName for p in parts] == ["Ana", "Eli"]          # the higher part on top
    assert parts[0].recurse().getElementsByClass(harmony.ChordSymbol)  # chord names above the top staff only
    assert not parts[1].recurse().getElementsByClass(harmony.ChordSymbol)
    assert any(n.lyric for n in parts[1].recurse().notes)          # each staff has the words


def test_guitar_midi_track_is_a_nylon_guitar():
    from omr_coral.accompaniment import to_midi
    from omr_coral.my_voice import guitar_part
    d = _hymn()
    d = dict(d, voices=[{"id": "mine", "name": "Mi voz", "notes": d["voices"][0]["notes"]},
                        {"id": "guitar", "name": "Guitarra", "inst": "guitar", "notes": guitar_part(d)}])
    mid = to_midi(d, {"mine": 1, "guitar": 0.75}, 80, 2)
    assert mid[:4] == b"MThd" and int.from_bytes(mid[10:12], "big") == 3   # tempo + 2 tracks
    assert b"Guitarra" in mid and bytes([0xC1, 24]) in mid                 # program 24 = nylon guitar
