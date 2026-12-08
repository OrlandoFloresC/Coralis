"""The accompaniment track («Crear pista»): chords read from the four voices, the three styles,
the introduction and interludes, and what gets saved (MIDI, two-staff score)."""

from omr_coral.accompaniment import STYLES, accompany, harmony, name_chord, to_midi, to_score


def _hymn():
    """Two stanzas of a tiny hymn in C, 4/4: I IV V I per measure (whole notes), a silent measure between."""
    chords = [(72, 64, 55, 48), (72, 65, 57, 53), (71, 62, 55, 43), (72, 64, 55, 48)]
    measures, voices = [], {v: [] for v in ("soprano", "alto", "tenor", "bass")}
    t = 0.0
    for stanza in range(2):
        for ch in chords:
            measures.append({"start": t, "length": 4.0, "time": [4, 4], "number": len(measures) + 1,
                             "silent": False, "key": 0})
            for v, m in zip(voices, ch):
                voices[v].append({"start": t, "dur": 4.0, "midi": m})
            t += 4
        if stanza == 0:
            measures.append({"start": t, "length": 4.0, "time": [4, 4], "number": len(measures) + 1,
                             "silent": True, "key": 0})
            t += 4
    return {"ok": True, "title": "Prueba", "tempo": None, "measures": measures, "key": 0, "stanzas": [0, 5],
            "voices": [{"id": v, "name": v, "notes": ns, "words": []} for v, ns in voices.items()]}


def test_name_chord():
    assert name_chord({0, 4, 7}, 0)[:2] == (0, "M")
    assert name_chord({7, 11, 2, 5}, 7)[:2] == (7, "7")
    assert name_chord({9, 0, 4}, 9)[:2] == (9, "m")


def test_harmony_follows_the_voices():
    segs = harmony(_hymn())
    roots = [(s["root"], s["quality"]) for s in segs[:4]]
    assert roots == [(0, "M"), (5, "M"), (7, "M"), (0, "M")]
    assert all(s["written"] for s in segs)


def test_every_style_adds_a_piano_with_intro_and_interlude():
    data = _hymn()
    for style in STYLES:
        out = accompany(data, style)
        piano = out["voices"][-1]
        assert piano["id"] == "piano" and piano["notes"]
        assert out["accomp"]["intro_measures"] == 4
        body = [m for m in out["measures"] if not m.get("coda")]
        assert out["measures"][0]["intro"] and len(body) == len(data["measures"]) + 4
        assert len(out["measures"]) == len(body) + 2   # the «Amén» ending: IV → iv | I
        # the voices are shifted after the introduction
        assert out["voices"][0]["notes"][0]["start"] == 16
        # the silent measure between stanzas (index 4 + 4 intro measures) has piano notes
        silent = out["measures"][8]
        assert silent["silent"]
        assert any(silent["start"] <= n["start"] < silent["start"] + 4 for n in piano["notes"])
    assert len(data["measures"]) == 9   # the input is left alone


def test_without_intro_nor_interludes():
    out = accompany(_hymn(), "sostenido", intro=False, interludes=False)
    piano = out["voices"][-1]["notes"]
    assert out["accomp"]["intro_measures"] == 0
    assert not any(16 <= n["start"] < 20 for n in piano)


def test_low_melody_played_an_octave_higher():
    data = _hymn()
    for v in data["voices"][:2]:
        for n in v["notes"]:
            n["midi"] -= 12
    out = accompany(data, "himno", intro=False, fills=False, colors=False)
    top = max(n["midi"] for n in out["voices"][-1]["notes"])
    assert top == 72


def test_midi_and_score():
    out = accompany(_hymn(), "arpegio")
    mid = to_midi(out, {"piano": 1.0, "soprano": 0.5}, tempo=90, semitones=2)
    assert mid.startswith(b"MThd") and mid.count(b"MTrk") == 3   # tempo track + piano + soprano
    score = to_score(out, "Prueba", semitones=-2)
    parts = list(score.parts)
    assert len(parts) == 2
    assert len(parts[0].getElementsByClass("Measure")) == len(out["measures"])
    ks = parts[0].getElementsByClass("Measure").first().keySignature
    assert ks is not None and ks.sharps == -2   # C a whole tone down: B♭ major


def test_import_own_musicxml(tmp_path, monkeypatch):
    """A hymn written by hand (here a Bach chorale as MusicXML) joins the list; the same file again
    refreshes it instead of adding a copy; a file without music is refused and leaves nothing."""
    from music21 import corpus

    from omr_coral.gui import app as A

    work = tmp_path / "Coralis"
    work.mkdir()
    monkeypatch.setattr(A, "work_dir", lambda: work)
    src = tmp_path / "Coral de Bach.musicxml"
    corpus.parse("bach/bwv269").write("musicxml", fp=str(src))
    api = A.Api()
    r = api.import_own(str(src))
    assert r["ok"] and r["own"] and r["title"] == "Coral de Bach" and r["measures"]
    again = api.import_own(str(src))
    assert again["run_dir"] == r["run_dir"] and len(list(work.iterdir())) == 1
    data = api.accomp_playback(r["run_dir"], {"style": "arpegio"})
    assert data["ok"] and data["voices"][-1]["id"] == "piano" and data["voices"][-1]["notes"]
    empty = tmp_path / "vacio.xml"
    empty.write_text("<nada/>", encoding="utf-8")
    assert not api.import_own(str(empty))["ok"]
    assert len(list(work.iterdir())) == 1


def test_longer_interlude_between_stanzas():
    data = _hymn()
    out = accompany(data, "himno", intro=False, gap=3, fills=False)
    ms = out["measures"]
    assert len([m for m in ms if not m.get("coda")]) == len(data["measures"]) + 2 and out["accomp"]["gap"] == 3
    assert [m.get("interlude", False) for m in ms[4:7]] == [True, True, True]
    assert out["stanzas"] == [0, 7]
    # the second stanza moved two measures later; its notes too
    assert out["voices"][0]["notes"][4]["start"] == 28
    piano = out["voices"][-1]["notes"]
    # the first two interlude measures repeat the stanza's last two (V and I)
    echo = sorted(n["midi"] for n in piano if 16 <= n["start"] < 20 and n["midi"] >= 60)
    orig = sorted(n["midi"] for n in piano if 8 <= n["start"] < 12 and n["midi"] >= 60)
    assert echo == orig
    # and the last one gives the dominant on its last beat
    assert any(n["start"] == 27 for n in piano)
    assert len(data["measures"]) == 9 and "interlude" not in data["measures"][4]


def _chord_at(piano, t):
    return sorted({n["midi"] % 12 for n in piano if n["start"] <= t < n["start"] + n["dur"]})


def test_preparacion_de_segunda_before_the_next_stanza():
    """Two beats before stanza 2 comes in (in C): D7 («preparación de segunda»), then G7 («segunda»)."""
    out = accompany(_hymn(), "sostenido", intro=False, sus=False)
    piano = out["voices"][-1]["notes"]
    assert set(_chord_at(piano, 18)) >= {6, 0}   # D7: F♯ and C
    assert set(_chord_at(piano, 19)) >= {11, 5}   # G7: B and F
    plain = accompany(_hymn(), "sostenido", intro=False, prep=False, sus=False)["voices"][-1]["notes"]
    assert 6 not in _chord_at(plain, 18) and set(_chord_at(plain, 19)) >= {11, 5}   # only the dominant


def test_key_change_prepared_where_the_choir_rests():
    """C major, then G major (4 measures, with F♯) after two beats of rest: the piano plays A7 → D7
    in the rest. A change of one measure only (a misread key signature) is left alone."""
    def build(g_measures):
        data = _hymn()
        data["measures"] = data["measures"][:4]
        for v in data["voices"]:
            v["notes"] = [n for n in v["notes"] if n["start"] < 16]
            v["notes"][-1]["dur"] = 4.0
        for i in range(g_measures):
            t = 16.0 + 4 * i
            data["measures"].append({"start": t, "length": 4.0, "time": [4, 4], "number": 5 + i,
                                     "silent": False, "key": 1})
            for v, m in zip(data["voices"], (74, 66, 62, 50) if i % 2 else (74, 71, 67, 55)):
                v["notes"].append({"start": t + (2.0 if i == 0 else 0.0), "dur": 2.0 if i == 0 else 4.0, "midi": m})
        return data

    out = accompany(build(4), "himno", intro=False, interludes=False)
    assert out["accomp"]["key_changes_prepared"] == 1
    piano = out["voices"][-1]["notes"]
    assert {1, 7} <= set(_chord_at(piano, 16))    # A7: C♯ and G
    assert {6, 0} <= set(_chord_at(piano, 17))    # D7: F♯ and C
    off = accompany(build(4), "himno", intro=False, interludes=False, key_prep=False)
    assert off["accomp"]["key_changes_prepared"] == 0
    assert accompany(build(1), "himno", intro=False, interludes=False)["accomp"]["key_changes_prepared"] == 0


def test_the_piano_does_not_double_the_choir_unless_asked():
    """While the choir sings, the right hand plays chords (voice-led), not the melody; the introduction
    plays the tune; «melody» puts it back; «himno» (for rehearsals) plays the 4 voices."""
    data = _hymn()
    for v in data["voices"]:
        if v["id"] == "soprano":   # a tune that moves: G A B C on every measure
            v["notes"] = [{"start": m * 4 + b, "dur": 1.0, "midi": (67, 69, 71, 72)[b]}
                          for m in range(9) if m != 4 for b in range(4)]
    for style in ("arpegio", "sostenido"):
        out = accompany(data, style)
        n_intro = out["accomp"]["intro_measures"]
        t0 = out["measures"][n_intro]["start"]
        piano = out["voices"][-1]["notes"]
        sop = [n for n in out["voices"][0]["notes"] if n["start"] >= t0]
        doubled = sum(1 for s in sop if any(p["start"] == s["start"] and p["midi"] == s["midi"] for p in piano))
        assert doubled < len(sop) / 2, style
        assert any(p["midi"] == 69 and p["start"] < t0 for p in piano)   # the tune in the introduction
        with_tune = accompany(data, style, melody=True)["voices"][-1]["notes"]
        assert all(any(p["start"] == s["start"] and p["midi"] == s["midi"] for p in with_tune) for s in sop)


def test_endings():
    """The track does not stop dead: «amen» = IV → iv → I (F, F minor, C in C), the last chord broken
    upwards and left to ring; «largo» one measure; «frase» the last phrase again, then the chord."""
    data = _hymn()
    out = accompany(data, "sostenido", intro=False, ending="amen", colors=False)
    coda = [m for m in out["measures"] if m.get("coda")]
    assert len(coda) == 2 and coda[0]["start"] == 36
    piano = out["voices"][-1]["notes"]
    assert {5, 9, 0} <= set(_chord_at(piano, 36))    # F major
    assert {5, 8, 0} <= set(_chord_at(piano, 38))    # F minor: A♭
    last = [n for n in piano if n["start"] == 40]
    assert {n["midi"] % 12 for n in last} == {0, 4, 7} and all("roll" in n for n in last)
    assert min(n["start"] + n["dur"] for n in last) > 44   # it keeps ringing past the last bar
    assert len([m for m in accompany(data, "sostenido", intro=False, ending="largo")["measures"] if m.get("coda")]) == 1
    frase = accompany(data, "sostenido", intro=False, ending="frase")
    assert len([m for m in frase["measures"] if m.get("coda")]) == 3


def test_acapella_stanza_and_muted_measures():
    data = _hymn()
    out = accompany(data, "arpegio", intro=False, acapella=[2])
    piano = out["voices"][-1]["notes"]
    assert not any(20 <= n["start"] < 36 for n in piano)          # stanza 2 sung alone
    assert any(16 <= n["start"] < 20 for n in piano)              # but the way in is still played
    assert any(n["start"] >= 36 for n in piano)                   # and the ending
    out = accompany(data, "arpegio", intro=False, mute=[[2, 3]])
    piano = out["voices"][-1]["notes"]
    assert not any(4 <= n["start"] < 12 for n in piano) and any(n["start"] < 4 for n in piano)
    assert [m["number"] for m in out["measures"] if m.get("muted")] == [2, 3]


def test_variants_differ():
    data = _hymn()
    a, b, c = (accompany(data, "arpegio", intro=False, variant=v)["voices"][-1]["notes"] for v in (1, 2, 3))
    sig = lambda ns: sorted((n["start"], n["midi"]) for n in ns)
    assert sig(a) != sig(b) and sig(a) != sig(c) and sig(b) != sig(c)


def test_openings():
    """It does not come in all at once: «suave» grows from soft over the first measures with the first
    chord broken; «acorde» puts one measure with the key's chord in front; «directo» leaves it as it was."""
    data = _hymn()
    plain = accompany(data, "sostenido", intro=False, opening="directo")
    soft = accompany(data, "sostenido", intro=False, opening="suave")
    p0, p1 = plain["voices"][-1]["notes"], soft["voices"][-1]["notes"]
    first = [n for n in p1 if n["start"] == p1[0]["start"]]
    assert all("roll" in n for n in first)
    assert max(n["vel"] for n in first) < max(n["vel"] for n in p0 if n["start"] == p0[0]["start"])
    chord = accompany(data, "sostenido", intro=False, opening="acorde")
    assert chord["measures"][0]["number"] == "inicio" and len(chord["measures"]) == len(plain["measures"]) + 1
    lead = [n for n in chord["voices"][-1]["notes"] if n["start"] == 0]
    assert {n["midi"] % 12 for n in lead} == {0, 4, 7}
    sop = next(v for v in chord["voices"] if v["id"] == "soprano")["notes"]
    assert sop[0]["start"] == next(v for v in plain["voices"] if v["id"] == "soprano")["notes"][0]["start"] + 4


def test_score_with_choir():
    """The track's score with the four voices and their words above the piano, to see where to come in."""
    data = _hymn()
    sop = data["voices"][0]
    sop["words"] = [{"start": n["start"], "text": s, "syl": y}
                    for n, (s, y) in zip(sop["notes"], [("Can", "begin"), ("te", "middle"), ("mos", "end")])]
    out = accompany(data, "arpegio")
    score = to_score(out, "Prueba", choir=True)
    parts = list(score.parts)
    assert len(parts) == 6
    assert parts[0].partName == next(v["name"] for v in out["voices"] if v["id"] == "soprano")
    assert len(parts[0].getElementsByClass("Measure")) == len(out["measures"])
    sung = [n.lyrics[0].text for n in parts[0].recurse().notes if n.lyrics]
    assert sung == ["Can", "te", "mos"]


def test_score_with_choir_in_two_staves_keeps_the_slurs():
    """As in the hymnal: soprano and alto in one treble staff (stems up / down), baritone and bass in one
    bass staff; the words only once, on the soprano; the alto's slur is drawn while the soprano holds."""
    data = _hymn()
    sop, alto = data["voices"][0], data["voices"][1]
    sop["words"] = [{"start": n["start"], "text": "la", "syl": "single"} for n in sop["notes"]]
    first = alto["notes"][0]   # the alto moves under the soprano's held whole note: two halves under a slur
    alto["notes"][0:1] = [dict(first, dur=2.0), dict(first, start=first["start"] + 2, dur=2.0, midi=65, slur=True)]
    out = accompany(data, "arpegio")
    score = to_score(out, "Prueba", choir=True, layout_="2")
    parts = list(score.parts)
    assert [p.partName for p in parts[:2]] == ["soprano y alto", "tenor y bass"]
    upper = parts[0]
    assert len(list(upper.recurse().getElementsByClass("Slur"))) == 1
    assert {n.stemDirection for n in upper.recurse().notes} == {"up", "down"}
    assert all(not n.lyrics for n in upper.recurse().notes if n.stemDirection == "down")
    assert not any(n.lyrics for n in parts[1].recurse().notes)   # the men sing the same words: not twice
    from omr_coral.model.export import short_name
    assert short_name("Soprano y Alto") == "S. A." and short_name("Barítono y Bajo") == "Bar. B."
    assert parts[-1].partAbbreviation == "Pno."   # the name on every system after the first
    four = to_score(out, "Prueba", choir=True)
    assert len(list(four.parts[1].recurse().getElementsByClass("Slur"))) == 1


def test_more_tension_only_where_the_voices_allow_it():
    """C → F: the C gets its seventh (B♭, V7/IV); G → C: G7. A suspension or a secondary dominant
    that would rub against a sung note (E against F, C against D7's F♯…) is not added."""
    data = _hymn()
    out = accompany(data, "sostenido", intro=False, sections=[{"from": 1, "to": 4, "character": "tension"}])
    piano = out["voices"][-1]["notes"]
    assert 10 in _chord_at(piano, 1)          # C7
    assert 5 in _chord_at(piano, 9)           # G7
    assert 5 not in _chord_at(piano, 0.5)     # no Csus4 (the alto sings E)
    assert 6 not in _chord_at(piano, 7.5)     # no D7 under the sung F
    plain = accompany(data, "sostenido", intro=False)["voices"][-1]["notes"]
    assert 10 not in _chord_at(plain, 1)
    assert _chord_at(piano, 25) == _chord_at(plain, 25)   # stanza 2 untouched


def test_calmer_and_another_texture_in_a_stretch():
    data = _hymn()
    base = accompany(data, "arpegio", intro=False)["voices"][-1]["notes"]
    out = accompany(data, "arpegio", intro=False,
                    sections=[{"from": 2, "to": 3, "texture": "sostenido", "character": "calma"}])
    piano = out["voices"][-1]["notes"]
    inside = [n for n in piano if 4 <= n["start"] < 12]
    assert inside and min(n["dur"] for n in inside) >= 3.9   # held chords, not eighths
    assert max(n["vel"] for n in inside) < max(n["vel"] for n in base if 4 <= n["start"] < 12)
    assert [n for n in piano if n["start"] < 4] == [n for n in base if n["start"] < 4]
    silent = accompany(data, "arpegio", intro=False, sections=[{"from": 2, "to": 2, "texture": "silencio"}])
    assert not any(4 <= n["start"] < 8 for n in silent["voices"][-1]["notes"])


def test_stretches_of_the_intro_and_the_final_the_track_adds():
    data = _hymn()
    base = accompany(data, "arpegio", final={"measures": 2, "chords": 2})
    ms = base["measures"]
    coda = [m for m in ms if m.get("coda")]
    intro = [m for m in ms if m.get("intro")]
    assert len(coda) == 2 and intro
    a = coda[0]["start"]
    at = lambda out: [n for n in out["voices"][-1]["notes"] if n["start"] >= a - 1e-6]
    before = lambda out: [n for n in out["voices"][-1]["notes"] if n["start"] < a - 1e-6]
    assert at(base)
    # the final, measures 1-2 of it: silent, then held chords, then softer; the hymn does not change
    quiet = accompany(data, "arpegio", final={"measures": 2, "chords": 2},
                      sections=[{"part": "final", "from": 1, "to": 2, "texture": "silencio"}])
    assert not at(quiet) and before(quiet) == before(base)
    held = accompany(data, "arpegio", final={"measures": 2, "chords": 2},
                     sections=[{"part": "final", "from": 1, "to": 2, "texture": "sostenido"}])
    assert at(held) and min(n["dur"] for n in at(held)) >= 0.9 and at(held) != at(base)
    soft = accompany(data, "arpegio", final={"measures": 2, "chords": 2},
                     sections=[{"part": "final", "from": 2, "to": 2, "dynamic": "pp"}])
    b = coda[1]["start"]
    assert max(n["vel"] for n in at(soft) if n["start"] >= b) < max(n["vel"] for n in at(base) if n["start"] >= b)
    # a stretch of the final never touches the hymn's measures with the same numbers
    assert before(soft) == before(base)
    # the first measure of the introduction, silent
    i0 = intro[0]
    out = accompany(data, "arpegio", final={"measures": 2, "chords": 2},
                    sections=[{"part": "intro", "from": 1, "to": 1, "texture": "silencio"}])
    assert not any(i0["start"] <= n["start"] < i0["start"] + i0["length"] for n in out["voices"][-1]["notes"])


def test_chosen_chords_between_stanzas():
    """2 measures and 3 chords between the stanzas: I (3 beats) → IV (3) → V7 (2), into the entry."""
    out = accompany(_hymn(), "sostenido", intro=False, sus=False, between={"1": {"measures": 2, "chords": 3}})
    ms = out["measures"]
    assert [m["silent"] for m in ms[3:7]] == [False, True, True, False]
    piano = out["voices"][-1]["notes"]
    assert set(_chord_at(piano, 16.5)) >= {0, 4, 7}
    assert set(_chord_at(piano, 19.5)) >= {5, 9, 0}
    assert set(_chord_at(piano, 22.5)) >= {7, 11, 5}
    assert out["accomp"]["between"] == {"1": {"measures": 2, "chords": 3}}


def test_walking_bass_where_the_piano_plays_alone():
    """Chosen chords between the stanzas, with the bass walking: I → vi → IV → II7 → V7 in C goes
    C – A – F – F♯ – G (D7 over its third, F♯, climbs to G) instead of leaping to D."""
    out = accompany(_hymn(), "sostenido", intro=False, between={"1": {"measures": 2, "chords": 5}})
    piano = out["voices"][-1]["notes"]
    lows = {}
    for n in piano:
        if 16 <= n["start"] < 24 and n.get("hand") == "lh":
            lows[n["start"]] = min(lows.get(n["start"], 99), n["midi"])
    pcs = [v % 12 for _, v in sorted(lows.items())]
    assert pcs[0] == 0 and pcs[-1] == 7 and 6 in pcs and 2 not in pcs
    flat = accompany(_hymn(), "sostenido", intro=False, walk=False, between={"1": {"measures": 2, "chords": 5}})
    lows2 = {}
    for n in flat["voices"][-1]["notes"]:
        if 16 <= n["start"] < 24 and n.get("hand") == "lh":
            lows2[n["start"]] = min(lows2.get(n["start"], 99), n["midi"])
    assert 2 in [v % 12 for v in lows2.values()]   # root position: D under D7


def test_the_track_grows_from_stanza_to_stanza():
    data = _hymn()
    flat = accompany(data, "sostenido", intro=False, grow=False)["voices"][-1]["notes"]
    grown = accompany(data, "sostenido", intro=False)["voices"][-1]["notes"]
    first = lambda ns: [n for n in ns if n["start"] < 16]
    last = lambda ns: [n for n in ns if 20 <= n["start"] < 36]
    assert max(n["vel"] for n in first(grown)) < max(n["vel"] for n in first(flat))
    assert len(first(grown)) < len(first(flat))          # no low octaves yet
    assert len(last(grown)) > len(last(flat))            # chords struck on every beat
    assert max(n["vel"] for n in last(grown)) > max(n["vel"] for n in last(flat))


def test_fills_at_the_end_of_a_phrase():
    """A whole note held (4 beats): the right hand fills its second half with a run by step that
    leads to the next sung note (here C5 again: from below, B–A–G… up to it); not before a stanza.
    Only at a phrase's real end (a comma on its syllable, or the melody resting): a long note inside a
    phrase is left alone, as the pianists of the arrangements do."""
    data = _hymn()
    inside = accompany(data, "sostenido", intro=False, grow=False)   # no words: no phrase ends there
    assert inside["voices"][-1]["notes"] == accompany(data, "sostenido", intro=False, grow=False, fills=False)["voices"][-1]["notes"]
    data["voices"][0]["words"] = [{"start": 0.0, "text": "luz,", "syl": "single"}]
    out = accompany(data, "sostenido", intro=False, grow=False)
    plain = accompany(data, "sostenido", intro=False, grow=False, fills=False)
    extra = sorted((n["start"], n["midi"]) for n in out["voices"][-1]["notes"]
                   if (n["start"], n["midi"], n["dur"]) not in {(m["start"], m["midi"], m["dur"]) for m in plain["voices"][-1]["notes"]})
    run = [x for x in extra if 2 <= x[0] < 4]
    assert [t for t, _ in run] == [2.5, 3.0, 3.5] and [x % 12 for _, x in run] == [7, 9, 11]   # G A B → (C)
    assert all(b[1] - a[1] in (1, 2, -1, -2) for a, b in zip(run, run[1:]))
    assert not any(18 <= t < 20 for t, _ in extra)   # the way into stanza 2 is the preparation's
    two = _hymn()   # half notes without a comma: no fill
    for v in two["voices"]:
        v["notes"] = [dict(n, dur=2.0) for n in v["notes"]] + [dict(n, start=n["start"] + 2, dur=2.0) for n in v["notes"]]
    assert accompany(two, "sostenido", intro=False, grow=False)["voices"][-1]["notes"] == \
        accompany(two, "sostenido", intro=False, grow=False, fills=False)["voices"][-1]["notes"]


def test_rit_at_the_end_of_the_intro_and_before_the_last_chord():
    out = accompany(_hymn(), "sostenido")
    rit = out["rit"]
    assert rit[0][:2] == [12, 16] and rit[0][3] < 1          # the intro's last measure, back to tempo at 16
    assert rit[-1][2] == rit[-1][3] < 1                       # the final chord keeps the slower pace
    assert accompany(_hymn(), "sostenido", rit=False)["rit"] == []
    midi = to_midi(out, {"piano": 1.0}, 80)
    assert midi.count(b"\xff\x51\x03") > 5                  # tempo changes along the rit.
    texts = [e.content for e in to_score(out, "x", choir=True).recurse().getElementsByClass("TextExpression")]
    assert "rit." in texts and "a tempo" in texts


def test_suspension_before_the_choir_comes_in():
    """Three beats before stanza 2 (in C): D7 → G7sus4 (C held over G) → G7, and the choir enters on C.
    In the chosen chords of an interlude, the last V7 is suspended first too."""
    piano = accompany(_hymn(), "sostenido", intro=False)["voices"][-1]["notes"]
    assert set(_chord_at(piano, 17)) >= {6, 0}            # D7
    assert 0 in _chord_at(piano, 18) and 11 not in _chord_at(piano, 18)   # G7sus4: C, no B
    assert set(_chord_at(piano, 19)) >= {11, 5}           # G7
    out = accompany(_hymn(), "sostenido", intro=False, between={"1": {"measures": 2, "chords": 3}})
    p2 = out["voices"][-1]["notes"]
    assert 0 in _chord_at(p2, 22.5) and 11 not in _chord_at(p2, 22.5) and 11 in _chord_at(p2, 23.5)


def test_sober_colors():
    """IV with its major seventh where the choir allows it (F–A–C + E: the choir sings only F, A, C),
    and a ninth on top of the last chord; the tonic and the dominant stay plain."""
    data = _hymn()
    out = accompany(data, "sostenido", intro=False)
    piano = out["voices"][-1]["notes"]
    assert 4 in _chord_at(piano, 5)                        # Fmaj7: E
    plain = accompany(data, "sostenido", intro=False, colors=False)["voices"][-1]["notes"]
    assert 4 not in _chord_at(plain, 5)
    last_t = max(n["start"] for n in piano)
    assert 2 in {n["midi"] % 12 for n in piano if n["start"] == last_t}   # C(add9)
    assert _chord_at(piano, 1) == _chord_at(plain, 1)     # the tonic as it was

    sour = _hymn()
    sour["voices"][0]["notes"][1]["midi"] = 74   # the soprano sings D over F: E would rub against it
    assert 4 not in _chord_at(accompany(sour, "sostenido", intro=False)["voices"][-1]["notes"], 5)


def test_ending_like_the_beginning():
    """«Como en el principio»: after the last stanza the piano plays the introduction's music again (the
    first stanza's last phrase: 3 measures here) and then the final chord, broken and ringing."""
    out = accompany(_hymn(), "sostenido", ending="inicio", colors=False)
    coda = [m for m in out["measures"] if m.get("coda")]
    assert len(coda) == 4
    piano = out["voices"][-1]["notes"]
    intro = sorted((round(n["start"], 3), n["midi"]) for n in piano if n["start"] < 12)
    again = sorted((round(n["start"] - coda[0]["start"], 3), n["midi"]) for n in piano
                   if coda[0]["start"] <= n["start"] < coda[-1]["start"])
    assert {x for x in again} <= {x for x in intro} and len(again) > 4
    last = [n for n in piano if n["start"] == coda[-1]["start"]]
    assert {n["midi"] % 12 for n in last} == {0, 4, 7} and all("roll" in n for n in last)


def test_last_stanza_up_a_half_tone():
    data = _hymn()
    plain = accompany(data, intro=False)
    assert plain["accomp"]["modulate"] == 0
    out = accompany(data, intro=False, modulate=1)
    assert out["accomp"]["modulate"] == 1
    sop = out["voices"][0]["notes"]
    assert [n["midi"] for n in sop] == [72, 72, 71, 72, 73, 73, 72, 73]   # 2nd stanza a half tone up
    assert [m["key"] for m in out["measures"][:9]] == [0] * 5 + [-5] * 4   # C → D♭
    # the silent measure leads there: ends on the dominant of D♭ (A♭7 = A♭ C E♭ G♭)
    gap = out["measures"][4]
    piano = [n for n in out["voices"][-1]["notes"] if gap["start"] + 3 <= n["start"] < gap["start"] + 4]
    assert piano and {n["midi"] % 12 for n in piano} <= {8, 0, 3, 6}
    assert data["voices"][0]["notes"][4]["midi"] == 72   # the input is left alone
    # a single stanza: nothing to modulate
    one = dict(data, stanzas=[0])
    assert accompany(one, intro=False, modulate=2)["accomp"]["modulate"] == 0


def _straight_on():
    """Two stanzas written one after the other, no silent measure: the 2nd in F, after a rest."""
    data = _hymn()
    del data["measures"][4]   # the silent measure
    for m in data["measures"][4:]:
        m["start"] -= 4
        m["number"] -= 1
        m["key"] = -1
    for v in data["voices"]:
        for n in v["notes"]:
            if n["start"] >= 20:
                n["start"] -= 4
                n["midi"] += 5
        v["notes"][3]["dur"] = 3.0   # the 1st stanza ends with a rest
    data["stanzas"] = [0]
    return data


def test_stanzas_of_a_hymn_written_straight_on():
    from omr_coral.accompaniment import stanza_starts
    data = _straight_on()
    assert stanza_starts(data) == [0, 4]
    assert stanza_starts(_hymn()) == [0, 5]
    out = accompany(data, intro=False, gap=3)
    assert out["accomp"]["stanza_starts"] == [1, 5] and out["accomp"]["interludes"] == 1
    assert [m["silent"] for m in out["measures"][4:7]] == [True] * 3
    assert out["voices"][0]["notes"][4]["start"] == 16 + 12   # moved after the 3 measures
    # where the user says the stanzas start
    assert accompany(data, intro=False, starts=[1])["accomp"]["interludes"] == 0
    assert accompany(data, intro=False, interludes=False)["stanzas"] == [0]


def test_other_instruments():
    data = _hymn()
    out = accompany(data, extras=["strings", "flute", "organ"], colors=False)
    v = {x["id"]: x for x in out["voices"]}
    assert out["accomp"]["extras"] == ["strings", "flute", "organ"]
    # the strings play the chords of the piano: C F G C in the first stanza (4 intro measures before it)
    st = v["strings"]["notes"]
    at = lambda t: {n["midi"] % 12 for n in st if n["start"] <= t < n["start"] + n["dur"]}
    assert at(16.5) == {0, 4, 7} and at(20.5) == {5, 9, 0} and at(24.5) <= {7, 11, 2, 5}
    assert all(36 <= n["midi"] <= 79 for n in st)
    # the flute plays the melody where the choir does not sing (the introduction), and answers it where it
    # holds at a phrase's end (the piano's runs are hers then)
    fl = v["flute"]["notes"]
    assert fl and all(n["inst"] == "flute" for n in fl) and any(n["start"] < 16 for n in fl)
    assert not any(n.get("fill") for n in v["piano"]["notes"])
    assert not any(n.get("mel") and n["start"] < 16 for n in v["piano"]["notes"])   # the piano left it to the flute
    assert v["organ"]["notes"] and max(n["vel"] for n in v["organ"]["notes"]) < 0.35
    # the organ instead of the piano: held chords, the bass on the pedals
    org = accompany(data, "arpegio", lead="organ")
    lead = org["voices"][-1]
    assert lead["inst"] == "organ" and org["accomp"]["lead"] == "organ"
    assert any(n.get("inst") == "pedal" for n in lead["notes"])
    assert len(to_midi(out, {x["id"]: 1 for x in out["voices"]}, 80)) > 0
    names = [p.partName for p in to_score(out, "x").parts]
    assert names[:4] == ["Flauta", "Cuerdas", "Cuerdas", "Órgano"]


def test_passing_chords_and_descant():
    from omr_coral.accompaniment import _passing
    data = _hymn()
    segs = harmony(data)
    names = [(s["root"], s["quality"]) for s in _passing(segs, data)[:6]]
    # C (4 beats) → F: C7 on the last beat. F → G: no D7 (its F♯ against the F the alto sings); G → C: no
    # suspension (its C against the B the soprano sings): only what the choir allows
    assert names[:3] == [(0, "M"), (0, "7"), (5, "M")] and (2, "7") not in names and (7, "sus4") not in names
    assert harmony(data)[0]["quality"] == "M"   # (without the option nothing changes)
    out = accompany(data, extras=["flute", "strings", "organ"], descant=True, colors=False)
    v = {x["id"]: x for x in out["voices"]}
    last = out["measures"][out["stanzas"][-1]]["start"]
    d = [n for n in v["flute"]["notes"] if n["start"] >= last]
    sop = v["soprano"]["notes"]
    assert d and all(72 <= n["midi"] <= 86 for n in d)
    assert all(n["midi"] > max(s["midi"] for s in sop if s["start"] < n["start"] + n["dur"] and s["start"] + s["dur"] > n["start"]) for n in d)
    # strings and the soft organ apart: the organ lower
    org = max(n["midi"] for n in v["organ"]["notes"]); st = min(n["midi"] for n in v["strings"]["notes"] if n["hand"] == "rh")
    assert org <= 66 and st >= 64


def test_track_versions_by_name(tmp_path, monkeypatch):
    """A version keeps the track exactly as it was (the notes and the mix), whatever is changed later."""
    from music21 import corpus

    from omr_coral.gui import app as A

    work = tmp_path / "Coralis"
    work.mkdir()
    monkeypatch.setattr(A, "work_dir", lambda: work)
    src = tmp_path / "Coral.musicxml"
    corpus.parse("bach/bwv269").write("musicxml", fp=str(src))
    api = A.Api()
    run = api.import_own(str(src))["run_dir"]
    first = api.accomp_playback(run, {"style": "arpegio", "variant": 1, "save": True})
    assert api.accomp_save_version(run, "  Domingo ", {"style": "arpegio", "variant": 1}, {"piano": 0.7})["ok"]
    assert not api.accomp_save_version(run, "   ", {})["ok"]
    api.accomp_playback(run, {"style": "arpegio", "variant": 3, "extras": ["strings"], "save": True})
    v = api.accomp_playback(run, {"version": "Domingo"})
    assert v["accomp"]["version"] == "Domingo" and v["accomp"]["mix"] == {"piano": 0.7}
    assert v["voices"][-1]["notes"] == first["voices"][-1]["notes"] and v["accomp"]["variant"] == 1
    assert [x["name"] for x in api.accomp_versions(run)] == ["Domingo"]
    assert api.accomp_delete_version(run, "Domingo")["ok"] and api.accomp_versions(run) == []


def test_lessons_of_the_arrangements():
    """The soft ending up high, instruments joining in the second stanza, the cellos walking, and the
    diminished chord before vi."""
    from omr_coral.accompaniment import _passing, _seg
    data = _hymn()
    out = accompany(data, ending="alto", colors=False)
    coda = [m for m in out["measures"] if m.get("coda")]
    piano = out["voices"][-1]["notes"]
    last = [n for n in piano if n["start"] >= coda[-1]["start"] - 1e-6]
    assert len(coda) == 2 and max(n["midi"] for n in last) >= 76 and max(n["vel"] for n in last) <= 0.35
    rise = sorted((n for n in piano if coda[0]["start"] <= n["start"] < coda[-1]["start"]), key=lambda n: n["start"])
    assert [n["midi"] for n in rise] == sorted(n["midi"] for n in rise) and rise[0]["vel"] > rise[-1]["vel"]
    st = accompany(data, extras=["strings"], stagger=True)
    strings = next(v for v in st["voices"] if v["id"] == "strings")["notes"]
    first = (st["measures"][st["stanzas"][0]]["start"], st["measures"][st["stanzas"][0] + 4]["start"])
    assert not any(first[0] <= n["start"] < first[1] for n in strings)
    assert any(n["start"] < first[0] for n in strings) and any(n["start"] >= first[1] for n in strings)
    # C major, a long C then A minor: G♯°7 on the last beat (when the choir allows it)
    segs = [_seg(0, 4, 0, "M", 48), _seg(4, 8, 9, "m", 45)]
    d = {"measures": [{"start": 0, "length": 4, "time": [4, 4], "key": 0}, {"start": 4, "length": 4, "time": [4, 4], "key": 0}],
         "voices": [{"id": "soprano", "notes": [{"start": 0, "dur": 8, "midi": 74}]}]}
    got = [(s["root"], s["quality"]) for s in _passing(segs, d)]
    assert (8, "dim7") in got


def test_acapella_keeps_the_other_instruments_and_rit_after_interludes():
    """A stanza without piano still has the strings (only the lead is silenced), and every interlude
    slows down at its end, back to tempo when the choir sings again."""
    data = _hymn()
    out = accompany(data, "arpegio", intro=False, acapella=[2], extras=["strings"])
    piano = next(v for v in out["voices"] if v["id"] == "piano")["notes"]
    strings = next(v for v in out["voices"] if v["id"] == "strings")["notes"]
    assert not any(20 <= n["start"] < 36 for n in piano)
    assert any(20 <= n["start"] < 36 for n in strings)
    assert not any(n.get("quiet") for v in out["voices"] for n in v["notes"])
    out = accompany(data, "arpegio", intro=False)
    sung = sorted(n["start"] for v in out["voices"] if v["id"] in ("soprano", "alto", "tenor", "bass") for n in v["notes"])
    k = out["stanzas"][1]
    a = out["measures"][k - 1]["start"]
    z = min(s for s in sung if s >= a)
    assert [a, z, 1.0, 0.85] in out["rit"]


def test_wide_left_hand_arpeggio():
    """1-5-8-10: the bass low, then the fifth, the octave and the tenth, more than an octave wide."""
    data = _hymn()
    out = accompany(data, "arpegio", intro=False, interludes=False, wide=True, grow=False, walk=False)
    lh = [n for n in out["voices"][-1]["notes"] if n.get("hand") == "lh" and n["start"] < 4]
    first = sorted({n["midi"] for n in lh})
    assert first[0] < 48 and first[-1] - first[0] > 12 and max(first) <= 64
    assert "wide" not in out and out["accomp"]["wide"]
    narrow = accompany(data, "arpegio", intro=False, interludes=False, grow=False, walk=False)
    assert sorted((n["start"], n["midi"]) for n in narrow["voices"][-1]["notes"]) != \
        sorted((n["start"], n["midi"]) for n in out["voices"][-1]["notes"])


def test_bass_climbs_into_the_stanza():
    """5 – 6 – 7 → 1 under the dominant before the choir comes in on the tonic chord."""
    data = _hymn()
    out = accompany(data, "arpegio", climb=True)
    assert out["accomp"]["climbed"] >= 1
    k = out["stanzas"][1]
    sung = sorted(n["start"] for v in out["voices"] if v["id"] in ("soprano", "alto", "tenor", "bass") for n in v["notes"])
    entry = min(s for s in sung if s >= out["measures"][k]["start"])
    lh = sorted((n["start"], n["midi"]) for n in out["voices"][-1]["notes"]
                if n.get("hand") == "lh" and entry - 3 <= n["start"] < entry)
    steps = [x for _t, x in lh]
    assert len(steps) >= 2 and all(0 < b - a <= 2 for a, b in zip(steps, steps[1:]))
    assert steps[-1] % 12 == 11   # the leading tone of C, then C
    assert accompany(data, "arpegio")["accomp"]["climbed"] == 0


def test_borrowed_chords_ending():
    """(I) → ♭VII → ♭VI → ♭VII → I: in C, C – B♭ – A♭ – B♭ – C, the bass by whole steps (the choir's last
    chord goes on first, so the change is not a jolt)."""
    data = _hymn()
    out = accompany(data, "arpegio", intro=False, ending="prestado", colors=False)
    coda = [m for m in out["measures"] if m.get("coda")]
    assert len(coda) == 3
    lh = sorted((n["start"], n["midi"]) for n in out["voices"][-1]["notes"]
                if n.get("hand") == "lh" and n["start"] >= coda[0]["start"] - 1e-6)
    roots = []
    for t, x in lh:
        if not roots or roots[-1][0] != t:
            roots.append((t, x))
    assert [x % 12 for _t, x in roots] == [0, 10, 8, 10, 0]


def test_endings_keep_the_key_note_on_top():
    """Borrowed chords and the pedal ending: the tonic held on top over the changing chords; the pedal
    ending's bass stays on the tonic under I – IV/I – I – IV/I."""
    data = _hymn()
    for kind in ("prestado", "pedal"):
        out = accompany(data, "arpegio", intro=False, ending=kind, colors=False)
        coda = [m for m in out["measures"] if m.get("coda")]
        notes = [n for n in out["voices"][-1]["notes"] if n["start"] >= coda[0]["start"] - 1e-6]
        held = [n for n in notes if n.get("hand") == "rh" and n["midi"] % 12 == 0
                and n["dur"] >= coda[-1]["start"] - coda[0]["start"] - 1e-6]
        assert held, kind
        top = held[0]["midi"]
        assert all(n["midi"] < top for n in notes if n.get("hand") == "rh" and n["start"] < coda[-1]["start"] - 1e-6
                   and n is not held[0]), kind
    out = accompany(data, "arpegio", intro=False, ending="pedal", colors=False)
    coda = [m for m in out["measures"] if m.get("coda")]
    assert len(coda) == 4
    lh = [n for n in out["voices"][-1]["notes"] if n.get("hand") == "lh" and abs(n["start"] - coda[0]["start"]) < 1e-6]
    assert lh and all(n["midi"] % 12 == 0 and n["dur"] >= 2 * coda[0]["length"] - 1e-6 for n in lh)


def test_added_seconds_in_the_transitions():
    """The ninth added to I/IV/♭VII… where the piano links parts (never under a moving choir)."""
    data = _hymn()
    plain = accompany(data, "sostenido", ending="prestado", colors=False)
    out = accompany(data, "sostenido", ending="prestado", colors=False, seconds=True)
    assert out["accomp"]["seconds_added"] > 0 and plain["accomp"]["seconds_added"] == 0
    a = {(n["start"], n["midi"]) for n in plain["voices"][-1]["notes"]}
    new = [n for n in out["voices"][-1]["notes"] if (n["start"], n["midi"]) not in a]
    assert len(new) == out["accomp"]["seconds_added"]
    sung = [(n["start"], n["start"] + n["dur"]) for v in out["voices"] if v["id"] in ("soprano", "alto", "tenor", "bass")
            for n in v["notes"]]
    for n in new:   # where the choir sings, only over a chord it holds
        moving = [s for s, e in sung if n["start"] < s < n["start"] + n["dur"] - 1e-6]
        assert not moving


def test_strong_ending():
    """IV – V, then the tonic chord repeated in eighths with accents and held, loud and full."""
    data = _hymn()
    out = accompany(data, "arpegio", intro=False, ending="fuerte")
    coda = [m for m in out["measures"] if m.get("coda")]
    assert len(coda) == 2
    last = [n for n in out["voices"][-1]["notes"] if n["start"] >= coda[-1]["start"] - 1e-6]
    starts = sorted({n["start"] for n in last})
    assert len(starts) >= 3 and all({n["midi"] % 12 for n in last if n["start"] == t} == {0, 4, 7} for t in starts)
    assert max(n["vel"] for n in last) >= 0.85
    assert out["rit"][-1][2] > 0.8


def test_falling_bass_opening():
    """Before the introduction the bass falls by half steps from the tonic to the fifth: C B B♭ A A♭ G G."""
    data = _hymn()
    out = accompany(data, "arpegio", opening="bajo", colors=False)
    pre = [m for m in out["measures"] if m.get("number") == "inicio"]
    assert len(pre) == 4   # 4/4: one chord a half measure
    end = pre[-1]["start"] + pre[-1]["length"]
    lh = sorted((n["start"], n["midi"]) for n in out["voices"][-1]["notes"] if n.get("hand") == "lh" and n["start"] < end)
    bass = []
    for t, x in lh:
        if not bass or bass[-1][0] != t:
            bass.append((t, x))
    assert [x % 12 for _t, x in bass] == [0, 11, 10, 9, 8, 7, 7]
    assert out["accomp"]["intro_measures"] >= 4 + 1


def test_where_each_instrument_plays():
    """«all»: the flute also over the choir; «bars»: only in the chosen measures."""
    data = _hymn()
    auto = accompany(data, extras=["flute", "strings"])
    allf = accompany(data, extras=["flute", "strings"], where={"flute": {"mode": "all"}})
    flute = lambda o: next(v for v in o["voices"] if v["id"] == "flute")["notes"]
    sung = [(n["start"], n["start"] + n["dur"]) for v in auto["voices"] if v["id"] == "soprano" for n in v["notes"]]
    lo_s, hi_s = min(a for a, _ in sung), max(z for _, z in sung)
    over = lambda ns: sum(max(0, min(n["start"] + n["dur"], hi_s) - max(n["start"], lo_s)) for n in ns)
    assert over(flute(allf)) >= 0.9 * (hi_s - lo_s) > over(flute(auto))
    end = lambda o: max(n["start"] + n["dur"] for v in o["voices"] for n in v["notes"])
    assert max(n["start"] + n["dur"] for n in flute(allf)) == end(allf)
    bars = accompany(data, extras=["strings"], where={"strings": {"mode": "bars", "bars": "2-3"}})
    st = next(v for v in bars["voices"] if v["id"] == "strings")["notes"]
    spans = [(m["start"], m["start"] + m["length"]) for m in bars["measures"] if m.get("number") in (2, 3)]
    assert st and all(any(a - 1e-6 <= n["start"] < z for a, z in spans) for n in st)
    lo, hi = min(a for a, _ in spans), max(z for _, z in spans)
    assert all(n["start"] + n["dur"] <= hi + 1e-6 for n in st)


def test_more_movement_in_the_last_stanza():
    """«Más movimiento»: from the choir's entry in the last stanza up to the final rit., a little faster."""
    data = _hymn()
    plain = accompany(data)
    out = accompany(data, move=True)
    fast = [r for r in out["rit"] if r[2] == r[3] > 1]
    assert not any(r[2] == r[3] > 1 for r in plain["rit"]) and len(fast) == 1
    a, z = fast[0][:2]
    k = out["stanzas"][-1]
    sung = sorted(n["start"] for v in out["voices"] if v["id"] == "soprano" for n in v["notes"])
    assert a == next(s for s in sung if s >= out["measures"][k - 1]["start"])
    final = next(r for r in out["rit"] if abs(r[0] - z) < 1e-6)
    assert final[2] == fast[0][2] > final[3]       # the final rit. starts from the faster tempo
    only = accompany(data, move=True, rit=False)["rit"]
    assert only == [fast[0]]


def test_a_stretch_with_no_instrument_at_all():
    """«Sin piano» only silences the piano; «Sin ningún instrumento» leaves the choir alone there."""
    data = _hymn()
    sec = lambda t: [{"from": 2, "to": 3, "texture": t}]
    nopiano = accompany(data, extras=["strings", "flute"], sections=sec("silencio"))
    none = accompany(data, extras=["strings", "flute"], sections=sec("nada"))
    spans = [(m["start"], m["start"] + m["length"]) for m in none["measures"] if m.get("number") in (2, 3)]
    inside = lambda o, vid: [n for v in o["voices"] if v["id"] == vid for n in v["notes"]
                             if any(n["start"] < z - 1e-6 and n["start"] + n["dur"] > a + 1e-6 for a, z in spans)]
    assert not inside(nopiano, "piano") and inside(nopiano, "strings")
    assert not inside(none, "piano") and not inside(none, "strings") and not inside(none, "flute")
    assert inside(none, "strings") == [] and any(n for v in none["voices"] if v["id"] == "strings" for n in v["notes"])


def test_the_orchestra():
    """Every instrument plays its own part, in its register; brass and timpani wait for the last stanza
    (when the program decides) and play from the start with «all»; they get their own staves and MIDI sounds."""
    from omr_coral.accompaniment import EXTRAS, EXTRA_GROUPS, to_midi, to_score
    data = _hymn()
    every = [x for x in EXTRAS if x != "organ"]
    out = accompany(data, extras=every)
    got = {v["id"]: v["notes"] for v in out["voices"] if v.get("inst")}
    assert set(every) <= set(got) and sorted(x for _g, xs in EXTRA_GROUPS for x in xs) == sorted(EXTRAS)
    reg = {"trumpet": (64, 81), "horn": (50, 69), "trombone": (45, 62), "tuba": (29, 40), "bassoon": (36, 47),
           "timpani": (41, 52), "harp": (36, 81)}
    for x, (lo, hi) in reg.items():
        assert all(lo <= n["midi"] <= hi for n in got[x]), x
    last = out["measures"][out["stanzas"][-1]]["start"]
    for x in ("trumpet", "trombone", "tuba", "timpani"):
        assert min(n["start"] for n in got[x]) >= last - 1e-6, x
    sung = [(n["start"], n["start"] + n["dur"]) for v in out["voices"] if v["id"] == "soprano" for n in v["notes"]]
    assert not any(any(a <= n["start"] < z for a, z in sung) for n in got["harp"])   # the harp: where the choir rests
    allt = accompany(data, extras=["trumpet"], where={"trumpet": {"mode": "all"}})
    assert min(n["start"] for v in allt["voices"] if v["id"] == "trumpet" for n in v["notes"]) < last
    names = [p.partName for p in to_score(out, "x").parts]
    assert "Trompetas" in names and "Timbales" in names and names.index("Flauta") < names.index("Cornos") < names.index("Cuerdas")
    midi = to_midi(out, {v["id"]: 1 for v in out["voices"]}, 80)
    assert bytes([0xC0 | 9 + 1, 56]) in midi or any(bytes([0xC0 | ch, 56]) in midi for ch in range(16))   # GM trumpet


def test_more_passing_chords():
    """The «more» level (Callipari): V → V+ → I, a secondary dominant first suspended, a minor chord
    coming in through its sus2; each only where nothing sung rubs against it."""
    from omr_coral.accompaniment import _more_passing, _seg
    sing = lambda *ms: {"soprano": [{"start": 0, "dur": 4, "midi": m} for m in ms]}
    five, one = _seg(0, 4, 7, "M"), _seg(4, 8, 0, "M")
    out = _more_passing(five, one, 7, 0, 4, 2, 3, sing(71, 67))   # G B sung: G+ (D♯) fits
    assert [(s["quality"], s["start"], s["end"]) for s in out] == [("M", 0, 3), ("aug", 3, 4)]
    assert _more_passing(five, one, 7, 0, 4, 2, 3, sing(71, 62)) is None   # a D sung: no D♯ against it
    d7, g = _seg(0, 4, 2, "7"), _seg(4, 8, 7, "M")
    out = _more_passing(d7, g, 2, 7, 4, 2, 3, sing(62, 69))
    assert [s["quality"] for s in out] == ["7sus4", "7"]
    am = _seg(0, 4, 9, "m")
    assert [s["quality"] for s in _more_passing(am, None, 9, None, 4, 2, 3, sing(69, 64))] == ["sus2", "m"]
    assert _more_passing(am, None, 9, None, 4, 2, 3, sing(69, 60)) is None   # its C sung: no B against it
    plain = accompany(_hymn(), passing=1)["accomp"]["passing"]
    assert plain == 1 and accompany(_hymn(), passing=True)["accomp"]["passing"] == 1


def test_openings_over_a_pedal():
    """«dominante»: the fifth in the bass on every beat, the chords climbing to V7; «tonica»: the key's
    note held under I – ii – ♭VII – IV – iv – I. Three measures in front, in 4/4."""
    data = _hymn()
    plain = accompany(data, "sostenido", intro=False, opening="directo")
    for kind in ("dominante", "tonica"):
        out = accompany(data, "sostenido", intro=False, opening=kind)
        assert [m["number"] for m in out["measures"][:3]] == ["inicio"] * 3
        assert len(out["measures"]) == len(plain["measures"]) + 3
        pre = [n for n in out["voices"][-1]["notes"] if n["start"] < 12]
        lh = {n["midi"] % 12 for n in pre if n["hand"] == "lh"}
        assert lh == ({7} if kind == "dominante" else {0})
    dom = accompany(data, "sostenido", intro=False, opening="dominante")["voices"][-1]["notes"]
    tops = [max(n["midi"] for n in dom if n["start"] == t and n["hand"] == "rh") for t in range(0, 12, 2)]
    assert tops == sorted(tops) and len(set(tops)) == 6            # the top note climbs
    assert {n["midi"] % 12 for n in dom if n["start"] == 10 and n["hand"] == "rh"} <= {7, 11, 2, 5}   # V7
    assert len([n for n in dom if n["hand"] == "lh" and n["start"] < 12 and n["midi"] % 12 == 7]) >= 12


def test_big_amen_and_fading_endings():
    data = _hymn()
    big = accompany(data, "sostenido", intro=False, ending="grande", colors=False)
    coda = [m for m in big["measures"] if m.get("coda")]
    assert len(coda) == 5
    piano = big["voices"][-1]["notes"]
    t0 = coda[0]["start"]
    bass = [min(n["midi"] for n in piano if n["start"] == t0 + 2 * i and n["hand"] == "lh") for i in range(8)]
    assert [b % 12 for b in bass] == [0, 11, 9, 7, 8, 5, 2, 7]           # the bass falls, then ♭VI iv iiø7 V7sus4
    held = [n for n in piano if n["start"] == t0 and n["dur"] >= 16 and n["hand"] == "rh"]
    assert held and held[0]["midi"] % 12 == 0                           # the key's note on top all along
    fade = accompany(data, "sostenido", intro=False, ending="apaga")
    coda = [m for m in fade["measures"] if m.get("coda")]
    assert len(coda) == 4
    piano = fade["voices"][-1]["notes"]
    last = [n for n in piano if n["start"] == coda[-1]["start"]]
    assert {n["midi"] % 12 for n in last} == {0, 7} and all(n["midi"] < 60 for n in last)   # the low open fifth
    vels = [max(n["vel"] for n in piano if n["start"] == coda[0]["start"] + 2 * i) for i in range(5)]
    assert vels == sorted(vels, reverse=True)                            # softer and softer


def test_last_stanza_broader_and_a_minor_third_up():
    data = _hymn()
    out = accompany(data, move="ancho")
    broad = [r for r in out["rit"] if r[2] == r[3] == 0.92]
    assert len(broad) == 1 and out["accomp"]["move"] == "ancho"
    assert accompany(data, move=True)["accomp"]["move"] == "rapido"
    up = accompany(data, intro=False, modulate=3)
    assert up["accomp"]["modulate"] == 3
    assert [n["midi"] for n in up["voices"][0]["notes"]][4:] == [75, 75, 74, 75]   # E♭
    assert up["measures"][5]["key"] == -3


def test_broadening_and_dominant_pedal_endings():
    data = _hymn()
    out = accompany(data, "sostenido", intro=False, ending="vaiven", colors=False)
    coda = [m for m in out["measures"] if m.get("coda")]
    assert len(coda) == 3
    piano = out["voices"][-1]["notes"]
    t0 = coda[0]["start"]
    tops = [max(n["midi"] for n in piano if n["start"] == t0 + 2 * i and n["hand"] == "rh") for i in range(4)]
    roots = [min(n["midi"] for n in piano if n["start"] == t0 + 2 * i) % 12 for i in range(4)]
    assert roots == [7, 0, 7, 0] and tops == sorted(tops) and len(set(tops)) == 4   # V – I – V – I, the top climbs
    dom = accompany(data, "sostenido", intro=False, ending="dominante", colors=False)
    coda = [m for m in dom["measures"] if m.get("coda")]
    assert len(coda) == 4
    piano = dom["voices"][-1]["notes"]
    pedal = {n["midi"] % 12 for n in piano if coda[0]["start"] <= n["start"] < coda[-1]["start"] and n["hand"] == "lh"}
    assert pedal == {7}                                                     # the bass stays on the fifth
    assert {n["midi"] % 12 for n in piano if n["start"] == coda[-1]["start"]} == {0, 4, 7}


def test_modulation_with_the_bass_climbing():
    """«sube»: into the new key the bass climbs by half steps, from the old dominant to the new one (C → D: G7sus –
    A♭7sus – A7sus – A7 – D, as many as fit, each on its root)."""
    from omr_coral.accompaniment import _modulation
    ms = _hymn()["measures"]
    segs = _modulation(16, 20, ms, 0, 2, True, True, climb=True)
    assert [(s["root"], s["quality"]) for s in segs] == [(7, "7sus4"), (8, "7sus4"), (9, "7sus4"), (9, "7")]
    segs = _modulation(16, 20, ms, 0, -5, True, True, climb=True)   # a half step (to D♭): the old I first
    assert [(s["root"], s["quality"]) for s in segs] == [(0, "M"), (7, "7sus4"), (8, "7sus4"), (8, "7")]
    out = accompany(_hymn(), intro=False, modulate=2, mod_way="sube")
    assert out["accomp"]["mod_way"] == "sube"
    gap = out["measures"][4]
    bass = [min(n["midi"] for n in out["voices"][-1]["notes"] if n["start"] == gap["start"] + b) % 12 for b in range(4)]
    assert bass == [7, 8, 9, 9]


def test_introductions_that_do_not_sound_cut_off():
    """«primera»: the first phrase, from where the hymn begins, ending in the way in (V7 before the choir);
    «propia»: four measures of its own, soft, the hymn's opening motive on top of a plan of chords that ends on
    the dominant (suspended, then resolved), the tune tagged for the flute."""
    data = _hymn()
    first = accompany(data, "sostenido", intro_kind="primera", opening="directo")
    n = first["accomp"]["intro_measures"]
    assert n == 4 and first["accomp"]["intro_kind"] == "primera"
    piano = first["voices"][-1]["notes"]
    assert {x["midi"] % 12 for x in piano if x["start"] == 0} >= {0, 4, 7}          # it begins where the hymn does (I)
    entry = first["measures"][n]["start"]
    assert {x["midi"] % 12 for x in piano if entry - 1 <= x["start"] < entry} <= {7, 11, 2, 5}   # V7 just before
    for v in (1, 2, 3):
        own = accompany(data, intro_kind="propia", variant=v, opening="directo")
        assert own["accomp"]["intro_measures"] == 4
        piano = own["voices"][-1]["notes"]
        intro = [x for x in piano if x["start"] < 16]
        mel = [x for x in intro if x.get("mel")]
        assert mel and mel[0]["midi"] % 12 == 0 and mel[0]["start"] == 0            # the motive (the hymn begins on C)
        last = [x for x in intro if 14 <= x["start"] < 16 and x.get("hand") == "lh"]
        assert {x["midi"] % 12 for x in last} <= {7, 11, 2, 5, 0}                     # the dominant (sus4, then 7)
        assert max(x["vel"] for x in intro if x["start"] < 4) < max(x["vel"] for x in intro if 8 <= x["start"] < 12)
        assert all("ch" in x for x in intro)
        # the left hand calm, as the pianists play alone: one note a figure (half a 4/4 measure), a step into
        # the next chord on the last beat now and then; never eighths
        lh = sorted({x["start"] for x in intro if x.get("hand") == "lh"})
        assert len(lh) <= 12 and all(abs(x - round(x)) < 1e-6 for x in lh)
    assert accompany(data, intro_kind="nada")["accomp"]["intro_kind"] == "frase"


def test_first_phrase_ends_where_the_phrase_ends():
    """The first-phrase introduction stops on the phrase's held note (the next phrase's pickup is not played),
    the left hand still moving on that chord, and the way in keeps the track's motion (not struck chords)."""
    data = _hymn()
    sop = data["voices"][0]["notes"]
    sop[3] = dict(sop[3], dur=3.0)                                   # bar 4: held 3 beats, then a pickup
    sop.insert(4, {"start": 15.0, "dur": 1.0, "midi": 67})
    out = accompany(data, "arpegio", intro_kind="primera", opening="directo", colors=False)
    n = out["accomp"]["intro_measures"]
    piano = out["voices"][-1]["notes"]
    last = out["measures"][n - 1]
    rh_after = [x for x in piano if x.get("hand") == "rh" and last["start"] < x["start"] < last["start"] + 4]
    assert rh_after and not any(x.get("mel") for x in rh_after)      # the next phrase's pickup is not played (only the way in)
    assert len([x for x in piano if x.get("hand") == "lh" and last["start"] < x["start"] < last["start"] + 4]) >= 3
    entry = out["measures"][n]["start"]
    way = [x for x in piano if entry - 3 <= x["start"] < entry and x.get("hand") == "lh"]
    assert len({x["start"] for x in way}) > 2                        # broken chords, not three blocks


def test_entry_and_final_chosen_by_measures_and_chords():
    """«Entrada» and «Final» in «Estrofas e interludios»: so many measures, so many chords."""
    out = accompany(_hymn(), entry={"measures": 2, "chords": 4}, final={"measures": 3, "chords": 3})
    ms = out["measures"]
    assert out["accomp"]["intro_measures"] == 2 and [m.get("intro") for m in ms[:3]] == [True, True, None]
    assert out["voices"][0]["notes"][0]["start"] == 8   # the choir comes in after the two measures
    coda = [m for m in ms if m.get("coda")]
    assert len(coda) == 3
    piano = out["voices"][-1]["notes"]
    # the last chord: C major, in the last measure of the final, ringing
    last = [n for n in piano if n["start"] >= coda[-1]["start"] - 1e-6]
    assert last and {n["midi"] % 12 for n in last} <= {0, 4, 7, 2}
    # IV → iv before it: F and A♭ in the final's first two measures
    before = {n["midi"] % 12 for n in piano if coda[0]["start"] - 1e-6 <= n["start"] < coda[-1]["start"] - 1e-6}
    assert 5 in before and 8 in before
    # the entry ends on the dominant (G, B, F)
    entry_end = {n["midi"] % 12 for n in piano if 6 - 1e-6 <= n["start"] < 8 - 1e-6}
    assert entry_end and entry_end <= {7, 11, 2, 5, 0}
    # automatic measures: as many as the chords need (two per 4/4 measure); one chord in one measure
    out = accompany(_hymn(), entry={"chords": 6}, final={"chords": 1})
    assert out["accomp"]["intro_measures"] == 3
    assert len([m for m in out["measures"] if m.get("coda")]) == 1
    # nothing chosen: as before (the «Amén» of two measures, four of introduction)
    out = accompany(_hymn(), entry={"measures": 0, "chords": 0}, final={})
    assert out["accomp"]["intro_measures"] == 4 and len([m for m in out["measures"] if m.get("coda")]) == 2


def _avg_vel(out, a, z):
    vs = [n["vel"] for n in out["voices"][-1]["notes"] if a - 1e-6 <= n["start"] < z - 1e-6 and not n.get("quiet")]
    return sum(vs) / len(vs) if vs else 0.0


def test_dynamics_plans_stanzas_and_marks():
    """pp … ff: the plan («Natural» grows, «Marcha» strong from the start), each stanza by hand, the marks."""
    plain = accompany(_hymn())
    assert plain["dyn_marks"] == []   # nothing chosen: as before
    out = accompany(_hymn(), dyn="auto")
    ms, st = out["measures"], out["stanzas"]
    one = (ms[st[0]]["start"], ms[st[0]]["start"] + 16)
    two = (ms[st[1]]["start"], ms[st[1]]["start"] + 16)
    assert _avg_vel(out, *two) > _avg_vel(out, *one) * 1.15   # mp → f
    assert _avg_vel(out, 0, ms[st[0]]["start"] - 4) < _avg_vel(plain, 0, ms[st[0]]["start"] - 4)   # the intro soft (p)
    texts = [t for _q, t in out["dyn_marks"]]
    assert texts[0] == "p" and "mp" in texts and "f" in texts and "cresc." in texts
    march = accompany(_hymn(), dyn="marcha")
    assert _avg_vel(march, 0, 4) > _avg_vel(plain, 0, 4)   # comes in strong, no fading in
    by_hand = accompany(_hymn(), dyn="auto", dyn_stanzas={"2": "pp"})
    assert _avg_vel(by_hand, *two) < _avg_vel(out, *two) * 0.6
    assert by_hand["accomp"]["dyn_stanzas"] == {"2": "pp"}
    # a stretch growing (crescendo): softer at its start than at its end
    sec = accompany(_hymn(), sections=[{"from": 1, "to": 4, "dynamic": "cresc"}])
    a = sec["measures"][sec["stanzas"][0]]["start"]
    assert _avg_vel(sec, a + 12, a + 16) > _avg_vel(sec, a, a + 4)
    assert any(t == "cresc." for _q, t in sec["dyn_marks"])
    # the score carries them
    to_score(out, "Prueba")


def test_falling_silent_ends_properly():
    """Measures without piano: the last two beats before them are held chords (no arpeggio cut off), softer,
    and nothing rings on into the silence; the piano comes back in softly."""
    out = accompany(_hymn(), "arpegio", mute=[[3, 3]])
    ms = out["measures"]
    k = next(i for i, m in enumerate(ms) if m.get("number") == 3)
    a, z = ms[k]["start"], ms[k]["start"] + ms[k]["length"]
    piano = [n for n in out["voices"][-1]["notes"] if not n.get("quiet")]
    assert not any(a - 1e-6 <= n["start"] < z - 1e-6 for n in piano)
    assert not any(n["start"] < a - 1e-6 and n["start"] + n["dur"] > a + 1e-6 for n in piano)
    last_two = [n for n in piano if a - 2 - 1e-6 <= n["start"] < a - 1e-6]
    assert last_two and min(n["start"] for n in last_two) >= a - 2 - 1e-6
    assert len({n["start"] for n in last_two}) <= 2   # held chords, not eighths
    assert all(n["dur"] >= 1 - 1e-6 for n in last_two)
    plain = accompany(_hymn(), "arpegio")
    assert _avg_vel(out, a - 4, a) < _avg_vel(plain, a - 4, a)   # diminuendo before it
    assert _avg_vel(out, z, z + 1) < _avg_vel(plain, z, z + 1)   # comes back in softly


def test_long_amen_far_away_ending_and_the_motive_passed_around():
    out = accompany(_hymn(), ending="amen_largo")
    coda = [m for m in out["measures"] if m.get("coda")]
    piano = [n for n in out["voices"][-1]["notes"] if n["start"] >= coda[0]["start"] - 1e-6]
    held = [n for n in piano if n["start"] < coda[-1]["start"] - 1e-6]
    assert {n["midi"] % 12 for n in held} <= {5, 9, 0}   # the fourth (F) held, the figure on its notes
    assert len([n for n in held if n["midi"] >= 72 and abs(n["dur"] - 0.5) < 1e-6]) >= 8
    assert {n["midi"] % 12 for n in piano if n["start"] >= coda[-1]["start"] - 1e-6} <= {0, 4, 7, 2}
    far = accompany(_hymn(), ending="lejos")
    p = [n for n in far["voices"][-1]["notes"] if n["start"] >= [m for m in far["measures"] if m.get("coda")][0]["start"] - 1e-6]
    assert min(n["midi"] for n in p) <= 36 and max(n["midi"] for n in p) >= 84
    # the introduction's motive from instrument to instrument (with one, it answers the piano)
    out = accompany(_hymn(), intro_kind="propia", extras=["flute", "oboe", "clarinet"], relay=True)
    z = [m for m in out["measures"] if m.get("intro")][-1]
    z = z["start"] + z["length"]
    who = {v["id"] for v in out["voices"] if v["id"] in ("flute", "oboe", "clarinet") and any(n["start"] < z for n in v["notes"])}
    assert who == {"flute", "oboe", "clarinet"} and out["accomp"]["relayed"] >= 2
    one = accompany(_hymn(), intro_kind="propia", extras=["flute"], relay=True)
    piano = next(v for v in one["voices"] if v["id"] == "piano")
    assert any(n.get("mel") and n["start"] < z for n in piano["notes"])
    off = accompany(_hymn(), intro_kind="propia", extras=["flute", "oboe"])
    assert not any(n["start"] < z for v in off["voices"] if v["id"] == "oboe" for n in v["notes"])


def test_the_pianists_figure_changes_from_stanza_to_stanza():
    out = accompany(_hymn(), figures=True, fills=False)
    assert out["accomp"]["figures"]
    piano = next(v for v in out["voices"] if v["id"] == "piano")["notes"]
    first = [m for m in out["measures"] if m.get("number") == 1][0]["start"]
    last = [m for m in out["measures"] if m.get("number") == 6][0]["start"]
    one = [n for n in piano if first - 1e-6 <= n["start"] < first + 4 - 1e-6]
    # stanza 1: light — the left hand bass, fifth on the off-beat, then the tenth held; the right hand only the chord
    assert sorted({n["start"] - first for n in one if n["hand"] == "lh"}) == [0, 0.5, 1, 2, 2.5, 3]
    assert {n["start"] - first for n in one if n["hand"] == "rh"} == {0}
    two = [n for n in piano if last - 1e-6 <= n["start"] < last + 4 - 1e-6]
    # the last stanza: full — a chord on every beat, the bass in octaves with a dotted rhythm
    assert {n["start"] - last for n in two if n["hand"] == "rh"} == {0, 1, 2, 3}
    lows = [n for n in two if n["hand"] == "lh" and abs(n["start"] - last) < 1e-6]
    assert len(lows) == 2 and abs(lows[0]["dur"] - 1.5) < 1e-6
    # off: as before
    assert not accompany(_hymn())["accomp"]["figures"]


def test_orchestral_parts_as_in_the_arrangements():
    ex = ["flute", "oboe", "bassoon", "trumpet", "tuba", "strings"]
    out = accompany(_hymn(), extras=ex, parts=True)
    v = {x["id"]: x["notes"] for x in out["voices"]}
    # the low instruments share the rhythm ♩. ♪ 𝅗𝅥 on a bass held the whole measure
    m = [n for n in v["tuba"] if n["start"] >= out["measures"][-1]["start"] - 20]
    durs = [n["dur"] for n in sorted(v["tuba"], key=lambda n: n["start"])][:3]
    assert durs == [1.5, 0.5, 2.0] and m
    # the brass come in at the middle of the last stanza
    last = out["stanzas"][-1]
    a = out["measures"][last]["start"]
    assert not [n for n in v["trumpet"] if a - 1e-6 <= n["start"] < a + 4]
    assert [n for n in v["trumpet"] if n["start"] >= a + 8 - 1e-6]
    off = accompany(_hymn(), extras=ex)
    assert not off["accomp"]["parts"] and len(off["voices"][-1]["notes"]) >= 0


def test_alternating_figure_bass_alone_then_low_note_and_pair_by_turns():
    out = accompany(_hymn(), style="alternando", fills=False, grow=False)
    assert out["accomp"]["style"] == "alternando"
    piano = next(v for v in out["voices"] if v["id"] == "piano")["notes"]
    a = [m for m in out["measures"] if m.get("number") == 1][0]["start"]
    bar = [n for n in piano if a - 1e-6 <= n["start"] < a + 4 - 1e-6]
    lh = [n for n in bar if n["hand"] == "lh"]
    assert len(lh) == 1 and abs(lh[0]["start"] - a) < 1e-6 and abs(lh[0]["dur"] - 4) < 1e-6   # the bass alone, held
    rh = sorted({round(n["start"] - a, 3) for n in bar if n["hand"] == "rh"})
    assert rh == [0.5, 1, 1.5, 2, 2.5, 3, 3.5]   # the right hand comes in an eighth later
    sizes = [len([n for n in bar if n["hand"] == "rh" and abs(n["start"] - a - t) < 1e-6]) for t in rh]
    assert sizes == [1, 2, 1, 2, 1, 2, 1]   # a low note, a pair, by turns
    walk = accompany(_hymn(), style="alternando", variant=2, fills=False, grow=False)
    p = next(v for v in walk["voices"] if v["id"] == "piano")["notes"]
    assert len([n for n in p if n["hand"] == "lh" and a - 1e-6 <= n["start"] < a + 4 - 1e-6]) == 2   # the bass walks


def test_cadential_six_four_only_where_the_choir_allows_it():
    from omr_coral.accompaniment import _cadential64
    d = _hymn()
    assert _cadential64(harmony(d), d)[1] == 0   # the choir sings the leading tone over V: it would rub
    for v in d["voices"]:   # the dominant measures without the leading tone: D, G, G, G
        for n in v["notes"]:
            if n["start"] in (8.0, 28.0):
                n["midi"] = {"soprano": 74, "alto": 67, "tenor": 55, "bass": 43}[v["id"]]
    segs, added = _cadential64(harmony(d), d)
    assert added == 2
    six4 = [s for s in segs if s["start"] == 8.0][0]
    assert (six4["root"], six4["quality"], six4["bass"] % 12) == (0, "M", 7)   # C over G
    assert [s for s in segs if s["start"] == 10.0][0]["quality"] == "7"
    out = accompany(d, cad64=True)
    assert out["accomp"]["cad64"] and out["accomp"]["cadences"] == 2
    assert not accompany(d)["accomp"]["cad64"]
    # where the piano plays alone: the way into the next stanza is II7 → I6/4 → V7 (instead of V7sus4)
    d = _hymn()
    o = accompany(d, cad64=True)
    st = o["measures"][o["stanzas"][-1]]["start"]
    p = next(v for v in o["voices"] if v["id"] == "piano")["notes"]
    six4 = sorted(n["midi"] for n in p if abs(n["start"] - (st - 2)) < 1e-6)
    assert six4[0] % 12 == 7 and {x % 12 for x in six4[1:]} == {0, 4, 7}   # C over G


def test_marked_bass_low_held_and_eighths_climbing():
    out = accompany(_hymn(), style="marcado", fills=False, grow=False)
    p = next(v for v in out["voices"] if v["id"] == "piano")["notes"]
    a = [m for m in out["measures"] if m.get("number") == 1][0]["start"]
    lh = sorted((round(n["start"] - a, 3), n["midi"]) for n in p if n["hand"] == "lh" and a - 1e-6 <= n["start"] < a + 2 - 1e-6)
    assert [t for t, _ in lh] == [0, 0.5, 1.0, 1.5]   # the bass, then 𝄾 ♪ ♪ ♩ climbing
    assert lh[0][1] < 48 and lh[1][1] < lh[2][1] < lh[3][1]
    rh = {round(n["start"] - a, 3) for n in p if n["hand"] == "rh" and a - 1e-6 <= n["start"] < a + 4 - 1e-6}
    assert rh == {0, 1, 2, 3}   # the chord on every beat


def test_opening_that_grows_and_ending_that_climbs():
    out = accompany(_hymn(), opening="crece", intro=False)
    p = next(v for v in out["voices"] if v["id"] == "piano")["notes"]
    intro = [m for m in out["measures"] if m.get("intro")]
    assert len(intro) == 6
    first = [n for n in p if n["start"] < 4 and n["hand"] == "rh"]
    last = [n for n in p if intro[-1]["start"] <= n["start"] < intro[-1]["start"] + 4 and n["hand"] == "rh"]
    assert max(n["vel"] for n in first) < max(n["vel"] for n in last)   # from pp, growing
    out = accompany(_hymn(), ending="subida")
    p = next(v for v in out["voices"] if v["id"] == "piano")["notes"]
    coda = [m for m in out["measures"] if m.get("coda")]
    assert len(coda) == 2
    up = sorted((n["start"], n["midi"]) for n in p if coda[0]["start"] + 2 - 1e-6 <= n["start"] < coda[1]["start"] and n["hand"] == "rh")
    assert len(up) == 4 and all(a[1] < b[1] for a, b in zip(up, up[1:]))   # eighths climbing the V7
    assert any(n.get("roll") is not None for n in p if n["start"] >= coda[1]["start"] - 1e-6)


def test_direct_modulation_through_the_new_dominant():
    from omr_coral.accompaniment import _modulation
    ms = [{"start": 0.0, "length": 4.0, "time": [4, 4], "key": 0}]
    segs = _modulation(0.0, 4.0, ms, 0, -5, True, True, direct=True)   # C → D♭
    assert [(s["root"], s["quality"]) for s in segs] == [(0, "M"), (8, "7")]   # C, then A♭7
    out = accompany(_hymn(), modulate=1, mod_way="directo")
    assert out["accomp"]["modulate"] == 1 and out["accomp"]["mod_way"] == "directo"


def test_recommended_settings_by_rules_same_answer_every_time():
    from omr_coral.accompaniment import recommend
    d = _hymn()
    a, b = recommend(d), recommend(d)
    assert a == b and a["why"]   # never at random, always with its reasons
    assert a["opts"]["style"] in ("arpegio", "alternando", "marcado", "pianista")
    praise = _hymn()
    words = "alabad al rey de gloria aleluya cantad con gozo victoria".split()
    praise["voices"][0]["words"] = [{"start": float(i), "text": w, "syl": "single"} for i, w in enumerate(words) if w != "-"]
    assert recommend(praise)["character"] == "alabanza"
    prayer = _hymn()
    words = "a tus pies me postro en oracion por tu sangre y tu cruz perdon".split()
    prayer["voices"][0]["words"] = [{"start": float(i), "text": w, "syl": "single"} for i, w in enumerate(words) if w != "-"]
    assert recommend(prayer)["character"] == "oracion"
    out = accompany(d, **{k: v for k, v in a["opts"].items()})
    assert out["voices"][-1]["notes"]


def test_like_a_pianist_calm_left_hand_and_the_tune_left_to_the_choir():
    """«Como un pianista» (measured in 30 arrangements for choir and piano): under the choir the left hand
    plays one bass note at each half of a 4/4 measure (root, then fifth while the chord lasts), in octaves
    only at the start of a stanza and on its last chord; the right hand never doubles the soprano's note."""
    d = _hymn()
    out = accompany(d, "pianista", intro=False, fills=False, grow=False, colors=False, passing=0)
    piano = out["voices"][-1]["notes"]
    sop = next(v for v in out["voices"] if v["id"] == "soprano")["notes"]
    sung = [m for m in out["measures"] if not m["silent"]]
    lh = [n for n in piano if n["hand"] == "lh"]
    beats = sum(m["length"] for m in sung)
    assert len({n["start"] for n in lh if any(m["start"] <= n["start"] < m["start"] + m["length"] for m in sung)}) <= 0.55 * beats
    # a whole-note chord: the bass, then its fifth at the half measure
    m2 = sung[1]
    lows = sorted((n["start"], n["midi"]) for n in lh if m2["start"] <= n["start"] < m2["start"] + 4)
    assert [t - m2["start"] for t, _ in lows] == [0.0, 2.0] and (lows[1][1] - lows[0][1]) % 12 in (5, 7)
    # the right hand leaves the soprano's note to the singers
    for n in sop:
        rh = [x["midi"] % 12 for x in piano if x["hand"] == "rh" and x["start"] <= n["start"] < x["start"] + x["dur"]]
        assert n["midi"] % 12 not in rh
    # octaves: only at the first chord of a stanza and on its last one
    octs = {n["start"] for n in lh for o in lh if o["start"] == n["start"] and o["midi"] == n["midi"] - 12
            and any(m["start"] <= n["start"] < m["start"] + m["length"] for m in sung)}
    firsts = {out["measures"][k]["start"] for k in out["stanzas"]}
    assert octs and all(t in firsts or any(m["start"] <= t < m["start"] + m["length"] for m in sung[3::4]) for t in octs)


def test_ending_with_the_choir_the_piano_a_little_after():
    """«coro» (as the pianists of 30 arrangements end): no new chords; the piano strikes the choir's last chord
    with it, moves in eighths under it while it holds, and finishes one measure after with that chord rolled."""
    out = accompany(_hymn(), "pianista", ending="coro", rit=False, colors=False)
    assert out["accomp"]["ending"] == "coro"
    coda = [m for m in out["measures"] if m.get("coda")]
    assert len(coda) == 1
    sung = [n for v in out["voices"] if v["id"] in ("soprano", "alto", "tenor", "bass") for n in v["notes"]]
    lo = max(n["start"] for n in sung)
    choir_end = max(n["start"] + n["dur"] for n in sung)
    piano = out["voices"][-1]["notes"]
    last_chord = {n["midi"] % 12 for n in sung if n["start"] == lo}
    after = [n for n in piano if n["start"] >= lo - 1e-6]
    assert {n["midi"] % 12 for n in after} <= last_chord | {(min(last_chord) + 0) % 12}   # only the choir's last chord
    assert any(abs(n["start"] - lo) < 1e-6 for n in after)                                   # struck with the choir
    assert any(abs(n["start"] - lo - 0.5) < 1e-6 for n in after)                             # moving under it
    last_on = max(n["start"] for n in piano)
    assert abs(last_on - coda[0]["start"]) < 1e-6 and coda[0]["start"] >= choir_end - 1e-6  # a little after
    assert all(n.get("roll") is not None for n in piano if n["start"] == last_on)


def test_like_a_pianist_the_fifth_not_played_ahead_of_the_next_bass():
    """I → V: the fifth of I is the bass of V; the pianist does not play it ahead: the bass goes an octave."""
    from omr_coral.accompaniment import style_pianist
    d = _hymn()
    segs = [{"start": 0.0, "end": 4.0, "root": 0, "quality": "M", "shape": (0, 4, 7), "bass": 48, "written": True},
            {"start": 4.0, "end": 8.0, "root": 7, "quality": "M", "shape": (0, 4, 7), "bass": 43, "written": True},
            {"start": 8.0, "end": 12.0, "root": 9, "quality": "m", "shape": (0, 3, 7), "bass": 45, "written": True}]
    lh = sorted((n["start"], n["midi"]) for n in style_pianist(d, segs, melody=False) if n["hand"] == "lh" and n["start"] > 0)
    at = dict(lh)
    assert abs(at[2.0] - 48) == 12                  # C: C, then C an octave away (not G, the next bass)
    assert (at[6.0] - at[4.0]) % 12 in (5, 7)       # G → A minor: G, then its fifth D as usual


def _minor_hymn(final=(69, 64, 57, 45)):
    """The tiny hymn in A minor (no key signature): i iv V i, a silent measure, i iv V and `final`."""
    chords = [(72, 64, 57, 45), (74, 65, 57, 50), (71, 64, 56, 40)]
    measures, voices = [], {v: [] for v in ("soprano", "alto", "tenor", "bass")}
    t = 0.0
    for stanza in range(2):
        for ch in chords + [final]:
            measures.append({"start": t, "length": 4.0, "time": [4, 4], "number": len(measures) + 1,
                             "silent": False, "key": 0})
            for v, m in zip(voices, ch):
                voices[v].append({"start": t, "dur": 4.0, "midi": m})
            t += 4
        if stanza == 0:
            measures.append({"start": t, "length": 4.0, "time": [4, 4], "number": len(measures) + 1,
                             "silent": True, "key": 0})
            t += 4
    return {"ok": True, "title": "Menor", "tempo": None, "measures": measures, "key": 0, "stanzas": [0, 5],
            "voices": [{"id": v, "name": v, "notes": ns, "words": []} for v, ns in voices.items()]}


def test_a_minor_hymn_is_played_in_minor():
    from omr_coral.accompaniment import minor_key
    assert minor_key(_minor_hymn()) == (True, False)
    assert minor_key(_hymn()) == (False, False)
    assert minor_key(_minor_hymn(final=(73, 64, 57, 45))) == (True, True)   # its own «tercera de picardía»
    out = accompany(_minor_hymn(), "sostenido", intro_kind="propia", ending="amen")
    assert out["accomp"]["minor"] and not out["accomp"]["picardy"]
    piano = out["voices"][-1]["notes"]
    first = out["voices"][0]["notes"][0]["start"]
    intro = {n["midi"] % 12 for n in piano if n["start"] < first}
    assert 8 in intro and 1 not in intro        # the leading tone G♯ (V major), never C♯
    last = max(n["start"] for n in piano)
    final = {n["midi"] % 12 for n in piano if n["start"] == last}
    assert {9, 0, 4} <= final and 1 not in final   # A minor at the end
    out = accompany(_minor_hymn(), "sostenido", ending="amen", picardy=True)
    last = max(n["start"] for n in out["voices"][-1]["notes"])
    assert 1 in {n["midi"] % 12 for n in out["voices"][-1]["notes"] if n["start"] == last}   # A major
    out = accompany(_minor_hymn(), "sostenido", mode="mayor")
    assert not out["accomp"]["minor"]


def test_dominant_of_the_dominant_over_the_tonic_bass():
    from omr_coral.accompaniment import _passing
    data = _hymn()
    for v, m in zip(data["voices"], (72, 60, 48, 48)):   # (the choir in unison on C: D7 fits over it)
        v["notes"][0] = {"start": 0.0, "dur": 4.0, "midi": m}
    segs = [{"start": 0.0, "end": 4.0, "root": 0, "quality": "M", "shape": (0, 4, 7), "bass": 48, "written": True},
            {"start": 4.0, "end": 8.0, "root": 7, "quality": "M", "shape": (0, 4, 7), "bass": 47, "written": True}]
    out = _passing(segs, data)
    two = next(s for s in out if s.get("passing"))
    assert two["root"] == 2 and two["quality"] == "7" and two["bass"] == 48   # D7/C, then G/B


def test_modulation_swaying_over_the_dominants():
    from omr_coral.accompaniment import _modulation
    ms = [{"start": 0.0, "length": 4.0, "time": [4, 4], "key": -2}, {"start": 4.0, "length": 4.0, "time": [4, 4], "key": 0}]
    segs = _modulation(0.0, 8.0, ms, -2, 0, True, True, sway=True)
    assert [s["pedal"] for s in segs[:-1]] == [5, 5, 5, 5, 7, 7, 7]   # over F (B♭'s V), then over G (C's V)
    assert (segs[0]["root"], segs[1]["root"]) == (3, 0) and (segs[-1]["root"], segs[-1]["quality"]) == (7, "7")


def test_quiet_fills_in_quarters():
    data = _hymn()
    quick = [n for n in accompany(data, "sostenido", fills=True)["voices"][-1]["notes"] if n.get("fill")]
    calm = [n for n in accompany(data, "sostenido", fills="negras")["voices"][-1]["notes"] if n.get("fill")]
    assert all(n["dur"] == 0.5 for n in quick) and all(n["dur"] == 1.0 for n in calm)


def test_midi_with_overlapping_slowdowns_finishes():
    # «Exaltado sea tu nombre»: an interlude rit. inside the introduction's rit. gave a negative delta and
    # the MIDI writer looped forever
    from omr_coral import accompaniment as M
    data = {"measures": [{"start": 4.0 * k, "length": 4.0, "time": [4, 4]} for k in range(6)], "voices": [],
            "rit": [[0.0, 8.0, 1.0, 0.8], [4.0, 8.0, 1.0, 0.85], [16.0, 20.0, 1.0, 0.7], [20.0, 84.0, 0.7, 0.7]]}
    midi = M.to_midi(data, {}, 90)
    assert midi.startswith(b"MThd")
    assert M._vlq(-5) == b"\x00"


def test_pianist_plays_the_root_under_short_inverted_chords():
    """The pianists walk by step much less than the sung bass (16 % of their bass moves against 29 %, 40
    arrangements): an inverted chord shorter than two beats gets its root in the left hand."""
    from omr_coral.accompaniment import _P_INV, harmony, style_pianist

    d = _hymn()
    segs = [s for s in harmony(d) if s["bass"] is not None and s["bass"] % 12 != s["root"] % 12
            and s["end"] - s["start"] < _P_INV]
    for s in segs:
        notes = style_pianist(d, [s], melody=False)
        lows = [n["midi"] for n in notes if n["hand"] == "lh" and abs(n["start"] - s["start"]) < 1e-6]
        assert min(lows) % 12 == s["root"] % 12


def test_modern_praise_is_busier_with_the_bass_in_octaves():
    """«Alabanza moderna» (the newer praise arrangements, Revive and Hosanna): the right hand strikes the chord in
    a rhythm, busier than «Como un pianista», and the bass goes in octaves."""
    d = _hymn()
    common = dict(intro=False, fills=False, grow=False, colors=False, passing=0)
    out = accompany(d, "moderno", **common)
    calm = accompany(d, "pianista", **common)
    sung = [m for m in out["measures"] if not m["silent"]]
    under = lambda ns, hand: len({n["start"] for n in ns if n.get("hand") == hand
                                  and any(m["start"] <= n["start"] < m["start"] + m["length"] for m in sung)})
    piano, calm_piano = out["voices"][-1]["notes"], calm["voices"][-1]["notes"]
    assert under(piano, "rh") > under(calm_piano, "rh")
    lh = [n for n in piano if n["hand"] == "lh"]
    assert any(o["midi"] == n["midi"] - 12 and o["start"] == n["start"] for n in lh for o in lh)


def test_one_phrase_a_cappella():
    """«Una frase a capela» (the pianists of 9 of 40 arrangements stop for a whole phrase): no piano from the
    choir's first note to the end of its first phrase (a held note), and the piano is back after it."""
    d = _hymn()
    out = accompany(d, "pianista", acapella_phrase="primera", intro=True)
    span = out["accomp"]["acapella_measures"]
    assert span and span[0] <= span[1]
    piano = [n for n in out["voices"][-1]["notes"] if not n.get("quiet")]
    sung = sorted(n["start"] for v in out["voices"] if v["id"] in ("soprano", "alto", "tenor", "bass") for n in v["notes"])
    first = sung[0]
    muted = [m for m in out["measures"] if m.get("muted")]
    assert muted and not any(m["start"] <= n["start"] < m["start"] + m["length"] for m in muted for n in piano)
    assert any(n["start"] >= muted[-1]["start"] + muted[-1]["length"] for n in piano)
    assert any(n["start"] < first for n in piano)   # the introduction still plays
    none = accompany(d, "pianista", acapella_phrase="")
    assert none["accomp"]["acapella_measures"] is None
