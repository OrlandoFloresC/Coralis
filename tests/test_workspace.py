"""The tab «Archivos» of a hymn: what the user saved is listed, Coralis' own files are not, and only files
right inside the hymn's folder can be opened."""

import omr_coral.gui.app as A


def test_files_of_lists_the_users_files(tmp_path):
    run = tmp_path / "Himno_20261220_120000"
    run.mkdir()
    for name in ("Himno.musicxml", "Himno - Bajo.mp3", "Himno - mi voz.pdf", "Himno.mid", "Himno (letra con acordes).txt",
                 "final.txt", "titulo.txt", "letra.txt", "notas.json", "pista.json", ".DS_Store"):
        (run / name).write_text("x", encoding="utf-8")
    (run / "report").mkdir()
    names = {f["name"]: f["kind"] for f in A.Api().files_of(str(run))}
    assert names == {"Himno.musicxml": "partitura", "Himno - Bajo.mp3": "audio", "Himno - mi voz.pdf": "pdf",
                     "Himno.mid": "midi", "Himno (letra con acordes).txt": "texto"}


def test_open_file_stays_inside_the_hymn(tmp_path, monkeypatch):
    run = tmp_path / "Himno"
    run.mkdir()
    (run / "a.pdf").write_text("x", encoding="utf-8")
    (tmp_path / "fuera.pdf").write_text("x", encoding="utf-8")
    opened = []
    monkeypatch.setattr(A, "_open_path", lambda p: opened.append(p.name))
    api = A.Api()
    assert api.open_file(str(run), "a.pdf") and opened == ["a.pdf"]
    assert not api.open_file(str(run), "../fuera.pdf")
    assert not api.open_file(str(run), "no-existe.pdf")
    assert opened == ["a.pdf"]


def _run(tmp_path):
    import json

    run = tmp_path / "Himno_20261220_120000"
    run.mkdir()
    (run / "notas.json").write_text(json.dumps([{"index": i, "label": str(i + 1)} for i in range(4)]), encoding="utf-8")
    (run / "validation.json").write_text(json.dumps({"doubtful_measures": ["2", "3"], "issues": [
        {"rule": "votacion", "severity": "aviso", "message": "no coinciden", "measure_label": "2", "voice": None},
        {"rule": "duracion", "severity": "error", "message": "falta un tiempo", "measure_label": "3", "voice": "bass"},
        {"rule": "estructura", "severity": "info", "message": "nada", "measure_label": "1", "voice": None}]}), encoding="utf-8")
    return run


def test_review_index_and_reviewed_mark(tmp_path):
    from omr_coral.model import corrections

    run = _run(tmp_path)
    api = A.Api()
    ms = api.review_index(str(run))["measures"]
    assert [m["doubt"] for m in ms] == [False, True, True, False]
    assert ms[1]["conflict"] and not ms[2]["conflict"] and ms[2]["severity"] == 2
    assert ms[0]["reasons"] == []   # «info» is not a reason to review
    assert api.set_reviewed(str(run), 2, True)
    assert api.review_index(str(run))["measures"][2]["reviewed"]
    assert corrections.load(run)["reviewed"] == {"2": True}
    assert not (run / A.PENDING).exists()   # a mark changes no note: nothing to rebuild
    api.set_reviewed(str(run), 2, False)
    assert not api.review_index(str(run))["measures"][2]["reviewed"]


def test_reviewed_follows_its_measure():
    from omr_coral.model.structure import rekey

    data = {"reviewed": {"1": True, "3": True}}
    rekey(data, {"op": "insert", "at": 2})
    assert data["reviewed"] == {"1": True, "4": True}
    rekey(data, {"op": "delete", "at": 1})
    assert data["reviewed"] == {"3": True}


def test_rebuild_goes_again_when_saved_meanwhile(tmp_path, monkeypatch):
    import omr_coral.pipeline as P

    run = _run(tmp_path)
    A._mark_pending(run, "primera")
    calls = []

    def fake(r, cfg):
        calls.append(1)
        if len(calls) == 1:   # the user saves again while the first rebuild runs
            A._mark_pending(run, "segunda")

    monkeypatch.setattr(P, "validate_run", fake)
    A.Api()._rebuild_until_fresh(run)
    assert len(calls) == 2 and not (run / A.PENDING).exists()


def test_marks_saved_in_the_hymn(tmp_path):
    run = _run(tmp_path)
    api = A.Api()
    assert api.marks_get(str(run)) == []
    assert api.marks_save(str(run), [{"from": 3, "to": 5, "note": "entrada"}])
    assert api.marks_get(str(run)) == [{"from": "3", "to": "5", "note": "entrada"}]
    assert not list(run.glob("*.tmp"))


def test_rehearsals_keep_order_and_spot_missing_hymns(tmp_path, monkeypatch):
    lib = tmp_path / "Coralis"
    lib.mkdir()
    for name in ("Uno_1", "Dos_2"):
        (lib / name).mkdir()
        (lib / name / "final.txt").write_text(f"{name.split('_')[0]}.musicxml", encoding="utf-8")
        (lib / name / f"{name.split('_')[0]} - 4 voces.mp3").write_text("x", encoding="utf-8")
    monkeypatch.setattr(A, "work_dir", lambda: lib)
    api = A.Api()
    assert api.rehearsals() == []
    assert api.rehearsals_save([{"id": "1", "name": "  Culto   sábado ", "date": "2026-12-27", "hymns": [
        {"folder": "Dos_2", "status": "listo", "notes": "respirar en c.4"}, {"folder": "Uno_1", "status": "raro"},
        {"folder": "Tres_3", "title": "Tres"}]}])
    r = api.rehearsals()[0]
    assert r["name"] == "Culto sábado" and [h["folder"] for h in r["hymns"]] == ["Dos_2", "Uno_1", "Tres_3"]
    assert [h["present"] for h in r["hymns"]] == [True, True, False]
    assert r["hymns"][1]["status"] == "pendiente" and r["hymns"][0]["notes"] == "respirar en c.4"
    assert r["hymns"][2]["title"] == "Tres"   # a missing hymn keeps its saved name
    res = api.rehearsal_collect("Culto sábado", [[str(lib / "Dos_2"), ["Dos - 4 voces.mp3", "../Uno_1/final.txt"]]])
    assert res["copied"] == 1
    assert (lib / "Ensayos" / "Culto sábado" / "01 Dos" / "Dos - 4 voces.mp3").exists()
    assert (lib / "Dos_2" / "Dos - 4 voces.mp3").exists()   # the original stays
    assert all(not (lib / "Ensayos").joinpath(x).exists() for x in ("final.txt",))


def test_library_counts_only_measures_not_reviewed(tmp_path):
    import json

    run = _run(tmp_path)
    api = A.Api()
    assert api._review_state(run, ["2", "3"]) == {"todo": 2, "hymn_reviewed": False, "reviewed_all": False}
    api.set_reviewed(str(run), 1, True)   # index 1 = label «2»
    assert api._review_state(run, ["2", "3"])["todo"] == 1
    api.set_reviewed(str(run), 2, True)
    assert api._review_state(run, ["2", "3"]) == {"todo": 0, "hymn_reviewed": False, "reviewed_all": True}
    api.set_reviewed(str(run), 1, False)
    api.set_reviewed(str(run), 2, False)
    res = api.set_hymn_reviewed(str(run), True)   # the whole hymn, at once
    assert res["ok"] and res["hymn_reviewed"] and res["todo"] == 0
    # a measure that becomes doubtful later counts again
    (run / "validation.json").write_text(json.dumps({"doubtful_measures": ["2", "3", "4"]}), encoding="utf-8")
    assert api._review_state(run, ["2", "3", "4"])["todo"] == 1
    assert "revisado.json" in A._INTERNAL_FILES   # not listed among the user's files
    assert api.set_hymn_reviewed(str(run), False)["hymn_reviewed"] is False
    assert not (run / A.HYMN_REVIEWED).exists()
