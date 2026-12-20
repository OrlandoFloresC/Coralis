"""Desktop window of Coralis: drop a score, press Convertir, open the result.

The window is HTML (index.html) shown by pywebview (WebView2 on Windows, WebKit on macOS).
JavaScript calls the methods of `Api` through `window.pywebview.api`; the work runs in a
background thread and reports back with `window.evaluate_js("onProgress(...)")`.
"""

from __future__ import annotations

import json
import re
import os
import shutil
import subprocess
import sys
import tempfile
import threading
import traceback
from datetime import datetime
from pathlib import Path

import webview
from platformdirs import user_documents_dir
from webview.dom import DOMEventHandler

from ..config import load_config

APP_NAME = "Coralis"
_LEARN_LOCK = threading.Lock()   # «Aprende» draws its examples one at a time
IMAGE_EXTS = {".png", ".jpg", ".jpeg", ".tif", ".tiff", ".bmp", ".webp"}
INPUT_EXTS = IMAGE_EXTS | {".pdf"}
HERE = Path(__file__).resolve().parent


def _free_port(first: int = 42001, tries: int = 20) -> int:
    """The window's page is served on a fixed local port (what the window remembers belongs to that address). If
    another Coralis already has it (the installed app and the one run from the code, both open), this window took
    the OTHER one's page: an old screen. So the first free port from 42001 on (each one keeps its own memories)."""
    import socket
    for port in range(first, first + tries):
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
            try:
                s.bind(("127.0.0.1", port))
                return port
            except OSError:
                continue
    return 0   # pywebview picks one


def _forget_old_pages() -> None:
    """A new version of Coralis must not show the old version's screens. The window keeps a copy of the
    pages it loaded (index.html, learn.js…) and, after an update, it went on using it: the 0.18.0 app showed
    the 0.17 window, without «⏺ Grabar». When the version changed since the last start, that copy (only the
    copy of the pages: what the window remembers, filters and options, stays) is thrown away."""
    from .. import __version__

    mark = _web_storage() / "version.txt"
    try:
        if mark.read_text(encoding="utf-8").strip() == __version__:
            return
    except OSError:
        pass
    caches: list[Path] = []
    if sys.platform == "darwin":   # WebKit's copy, per app (the .app; Python when run from the code)
        try:
            from Foundation import NSBundle
            bid = str(NSBundle.mainBundle().bundleIdentifier() or "")
        except Exception:  # noqa: BLE001
            bid = ""
        for b in {bid, "io.github.orlandofloresc.coralis"} - {""}:
            caches.append(Path.home() / "Library" / "Caches" / b / "WebKit" / "NetworkCache")
    elif sys.platform == "win32":   # WebView2 keeps it inside the storage folder
        root = _web_storage() / "EBWebView"
        if root.is_dir():
            caches += [p for prof in root.iterdir() if prof.is_dir() for p in (prof / "Cache", prof / "Code Cache")]
    for c in caches:
        shutil.rmtree(c, ignore_errors=True)
    try:
        mark.write_text(__version__ + "\n", encoding="utf-8")
    except OSError:
        pass


def _web_storage() -> Path:
    """Where the window keeps what it remembers (filters, options) between sessions."""
    if sys.platform == "win32":
        base = Path(os.environ.get("LOCALAPPDATA") or Path.home() / "AppData" / "Local")
    elif sys.platform == "darwin":
        base = Path.home() / "Library" / "Application Support"
    else:
        base = Path(os.environ.get("XDG_DATA_HOME") or Path.home() / ".local" / "share")
    d = base / "Coralis" / "webview"
    d.mkdir(parents=True, exist_ok=True)
    return d


def _nearest_key_shift(k: int) -> int:
    """A move to the same key by the shortest way: −11 → +1, −12 → 0, +7 → −5."""
    return ((int(k) + 6) % 12) - 6


def work_dir() -> Path:
    """Where the results go: Documents/Coralis (visible and easy to back up)."""
    d = Path(user_documents_dir()) / APP_NAME
    old = Path(user_documents_dir()) / "omr-coral"  # the folder before the app had its name
    if not d.exists() and old.is_dir():
        old.rename(d)
    d.mkdir(parents=True, exist_ok=True)
    return d


def _hide_child_consoles() -> None:
    """A windowed app on Windows opens a black console for every console program it runs
    (Audiveris, homr, pip). Ask Windows not to, for every subprocess of this process."""
    if os.name != "nt":
        return
    original = subprocess.Popen.__init__

    def init(self, *args, **kwargs):
        kwargs["creationflags"] = kwargs.get("creationflags", 0) | subprocess.CREATE_NO_WINDOW
        original(self, *args, **kwargs)

    subprocess.Popen.__init__ = init


def _open_path(path: Path) -> None:
    if sys.platform == "win32":
        os.startfile(str(path))  # noqa: S606
    elif sys.platform == "darwin":
        subprocess.Popen(["open", str(path)])
    else:
        subprocess.Popen(["xdg-open", str(path)])


PENDING = "pendiente_rehacer.txt"  # corrections saved, the score not rebuilt yet
# the tab «Archivos»: what each kind of file is, and Coralis' own files that are not for the user
_FILE_KINDS = {".musicxml": "partitura", ".mxl": "partitura", ".pdf": "pdf", ".mp3": "audio", ".m4a": "audio",
               ".wav": "audio", ".mp4": "video", ".webm": "video", ".mid": "midi", ".midi": "midi", ".txt": "texto"}
_INTERNAL_FILES = {"final.txt", "titulo.txt", "hombres.txt", "favorito.txt", "pendiente_rehacer.txt", "letra.txt",
                   "revisado.json"}
FAVORITE = "favorito.txt"   # ★ in the list of hymns
HYMN_REVIEWED = "revisado.json"   # «✓ Himno revisado»: the doubtful measures (labels) it had when the user marked it
OWN = "propio.json"
TRACK = "pista.json"   # the track as the user left it for this hymn
TRACK_VERSIONS = "pista_versiones.json"   # versions of the track saved by name (settings, mix and notes)
TRACK_KEYS = ("variant", "ending", "mute", "acapella", "opening", "sections", "between", "walk", "grow", "fills", "rit", "colors", "sus", "modulate", "starts", "lead", "extras", "passing", "descant", "stagger", "melody", "wide", "climb", "seconds", "where", "move", "mod_way", "intro_kind", "interludes", "entry", "final", "dyn", "dyn_stanzas", "relay", "figures", "parts", "cad64", "clean", "mode", "picardy", "acapella_phrase")   # a hymn the user wrote by hand (MuseScore / MusicXML), not read by Coralis


def _support_only(out: dict) -> None:
    """A track for a singer who plays the guitar: the piano keeps only its bass (under mi3) and the
    strings only the cellos and what sounds above the guitar's chords (la4 and up): the guitar is left
    the middle, where it strums."""
    for v in out["voices"]:
        if v["id"] == "piano":
            v["notes"] = [n for n in v["notes"] if n["midi"] < 52]
        elif v.get("inst") == "strings":
            v["notes"] = [n for n in v["notes"] if n["midi"] < 52 or n["midi"] >= 69]
    out["accomp"]["support"] = True


REHEARSALS = "ensayos.json"   # the repertoires, in Documentos/Coralis (versioned)
MARKS_FILE = "marcadores.json"   # «Compases difíciles» of a hymn (versioned; travels with its folder)


_RUN_LOCKS: dict[str, threading.Lock] = {}
_AUTO_RUNNING: set[str] = set()
_LOCKS_GUARD = threading.Lock()


def _safe_name(text: str) -> str:
    return re.sub(r'[\\/:*?"<>|]+', " ", str(text or "")).strip()[:80]


def _read_text(path: Path) -> str | None:
    try:
        return path.read_text(encoding="utf-8")
    except OSError:
        return None


def _mark_pending(run: Path, why: str) -> None:
    """Corrections saved, score not rebuilt yet. Each save writes a new revision number, so a rebuild
    that started before can tell that it is out of date."""
    import time

    (run / PENDING).write_text(f"{why}\nrevisión {time.time_ns()}\n", encoding="utf-8")


def _read_json(path: Path, default):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return default


def _write_json_atomic(path: Path, data) -> bool:
    """Written to a temporary file next to it, then swapped in: a crash never leaves half a file."""
    tmp = path.with_name(path.name + ".tmp")
    try:
        tmp.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
        os.replace(tmp, path)
        return True
    except OSError:
        tmp.unlink(missing_ok=True)
        return False


class Api:
    def __init__(self) -> None:
        self._window: webview.Window | None = None
        self._cfg = load_config(None)
        self._busy = False

    # ------------------------------------------------------------------ helpers
    def _fresh(self, run: Path) -> None:
        """Changes were saved without rebuilding: rebuild before showing or giving out results."""
        from ..pipeline import validate_run

        if (run / PENDING).exists():
            self._rebuild_until_fresh(run)

    def _lock_for(self, run: Path) -> threading.Lock:
        """One rebuild of a hymn at a time (editor in the background, opening, exporting)."""
        with _LOCKS_GUARD:
            return _RUN_LOCKS.setdefault(str(run.resolve()), threading.Lock())

    def _rebuild_until_fresh(self, run: Path) -> None:
        """Rebuild the score from the saved corrections. If more corrections were saved meanwhile (the
        marker changed), rebuild again: only the last revision is left as the result. The marker goes
        away only when the score has everything that was saved."""
        from ..pipeline import validate_run

        flag = run / PENDING
        with self._lock_for(run):
            for _ in range(6):
                token = _read_text(flag)
                validate_run(run, self._cfg)
                now = _read_text(flag)
                if now is None or now == token:
                    flag.unlink(missing_ok=True)
                    return
            # still changing after several rounds: the marker stays; it is rebuilt next time

    def autosave_rebuild(self, run_dir: str) -> dict:
        """The editor saved: update the score in the background. onAutoRebuild({run_dir, state})."""
        run = Path(run_dir)
        key = str(run.resolve())
        with _LOCKS_GUARD:
            if key in _AUTO_RUNNING:
                return {"ok": True, "queued": True}   # the running round sees the new marker and goes again
            _AUTO_RUNNING.add(key)

        def work():
            try:
                self._rebuild_until_fresh(run)
                self._js("onAutoRebuild", {"run_dir": run_dir, "state": "done",
                                           "pending": (run / PENDING).exists()})
            except Exception as e:  # noqa: BLE001
                traceback.print_exc()
                self._js("onAutoRebuild", {"run_dir": run_dir, "state": "error",
                                           "message": str(e) or e.__class__.__name__})
            finally:
                with _LOCKS_GUARD:
                    _AUTO_RUNNING.discard(key)

        threading.Thread(target=work, daemon=True).start()
        return {"ok": True}

    def review_index(self, run_dir: str) -> dict:
        """Every measure for «Revisar»: doubtful or not and why, if the readings disagreed (conflict),
        and if the user marked it as reviewed. Nothing is guessed: it is what the checks wrote."""
        from ..model import corrections

        run = Path(run_dir)
        notes = _read_json(run / "notas.json", [])
        info = _read_json(run / "validation.json", {})
        doubtful = {str(x) for x in info.get("doubtful_measures", [])}
        why: dict[str, list] = {}
        for it in info.get("issues", []):
            lab = it.get("measure_label")
            if lab is None or it.get("severity") == "info":
                continue
            why.setdefault(str(lab), []).append({"rule": it.get("rule"), "severity": it.get("severity"),
                                                 "voice": it.get("voice"), "text": it.get("message", "")})
        reviewed = corrections.load(run).get("reviewed") or {}
        out = []
        for m in notes:
            lab = str(m.get("label"))
            rs = why.get(lab, [])
            out.append({"index": m["index"], "label": lab, "doubt": lab in doubtful, "reasons": rs,
                        "conflict": any(r["rule"] in ("votacion", "sintesis") for r in rs),
                        "severity": sum(2 if r["severity"] == "error" else 1 for r in rs),
                        "reviewed": bool(reviewed.get(str(m["index"])))})
        return {"measures": out, "pending": (run / PENDING).exists()}

    def set_reviewed(self, run_dir: str, index: int, on: bool) -> bool:
        """«Marcar revisado»: only a mark (the notes do not change, nothing is rebuilt)."""
        from ..model import corrections

        run = Path(run_dir)
        data = corrections.load(run)
        marks = data.setdefault("reviewed", {})
        if on:
            marks[str(int(index))] = True
        else:
            marks.pop(str(int(index)), None)
        corrections.save(run, data)
        return True

    def _js(self, fn: str, payload) -> None:
        if self._window:
            self._window.evaluate_js(f"{fn}({json.dumps(payload, ensure_ascii=False)})")

    def _describe(self, paths: list[str]) -> list[dict]:
        out = []
        for p in paths:
            path = Path(p)
            if path.suffix.lower() in INPUT_EXTS and path.is_file():
                out.append({"path": str(path), "name": path.name})
        return out

    # ------------------------------------------------------------------ called from JavaScript
    def setup_needed(self) -> list[str]:
        """Score readers still missing (first run of the app)."""
        from ..tools import missing_tools

        return missing_tools(self._cfg)

    def start_setup(self) -> None:
        if self._busy:
            return
        self._busy = True
        threading.Thread(target=self._setup, daemon=True).start()

    def _setup(self) -> None:
        from .. import tools

        tools.set_progress(lambda msg, frac: self._js("onSetup", {"message": msg, "fraction": frac}))
        try:
            tools.install_missing(self._cfg)
            self._js("onSetupDone", {})
        except Exception as e:  # noqa: BLE001
            traceback.print_exc()
            self._js("onSetupError", {"message": str(e) or e.__class__.__name__})
        finally:
            tools.set_progress(None)
            self._busy = False

    def pick_files(self) -> list[dict]:
        types = ("Partituras (*.pdf;*.png;*.jpg;*.jpeg;*.tif;*.tiff;*.bmp;*.webp)", "Todos los archivos (*.*)")
        res = self._window.create_file_dialog(webview.FileDialog.OPEN, allow_multiple=True, file_types=types)
        return self._describe(list(res or []))

    # ------------------------------------------------------------------ the user's own hymns (MuseScore / MusicXML)
    def pick_own(self) -> list[str]:
        types = ("Partituras hechas a mano (*.mscz;*.musicxml;*.mxl;*.xml)", "Todos los archivos (*.*)")
        res = self._window.create_file_dialog(webview.FileDialog.OPEN, allow_multiple=True, file_types=types)
        return [str(p) for p in (res or [])]

    def import_own(self, path: str) -> dict:
        """A hymn the user wrote by hand: a .mscz (converted with MuseScore) or a MusicXML, copied to its own
        folder in Documentos/Coralis, to listen to it and make a track. The same file again refreshes it."""
        from ..model.score import VOICES, build_choral_score
        from ..tools import find_musescore

        src = Path(path)
        if not src.is_file():
            return {"ok": False, "error": f"No se encontró {src.name}."}
        ext = src.suffix.lower()
        if ext not in (".mscz", ".musicxml", ".mxl", ".xml"):
            return {"ok": False, "error": f"{src.name}: solo archivos de MuseScore (.mscz) o MusicXML."}
        title = src.stem.strip() or "Himno"
        run = next((d for d in work_dir().iterdir() if (d / OWN).is_file()
                    and _own_source(d) == str(src.resolve())), None)
        fresh = run is None
        safe = re.sub(r'[\\/:*?"<>|]+', " ", title).strip() or "Himno"
        if fresh:
            run = work_dir() / f"{safe}_{datetime.now():%Y%m%d_%H%M%S}"
            run.mkdir(parents=True)
        dest = final_file_of(run) if not fresh and final_file_of(run) else \
            run / f"{safe}{'.mxl' if ext == '.mxl' else '.musicxml'}"
        try:
            if ext == ".mscz":
                ms = find_musescore(self._cfg)
                if ms is None:
                    raise ValueError("para abrir archivos .mscz hace falta MuseScore 4 instalado "
                                     "(o expórtalo desde MuseScore como MusicXML)")
                tmp = run / "convirtiendo.musicxml"
                r = subprocess.run([str(ms), "-o", str(tmp), str(src)], capture_output=True, timeout=180)
                if not tmp.exists():
                    raise ValueError("MuseScore no pudo convertirlo"
                                     + (f" ({r.stderr.decode(errors='ignore').strip()[-200:]})" if r.stderr else ""))
                tmp.replace(dest)
            else:
                shutil.copyfile(src, dest)
            cs = build_choral_score(dest)
            sung = [v for v in VOICES if any(not e.is_rest for m in cs.measures for e in m.voices.get(v, []))]
            if not cs.measures or not sung:
                raise ValueError("no se encontraron notas")
        except Exception as e:  # noqa: BLE001  (a file that cannot be read: say so, leave nothing behind)
            traceback.print_exc()
            if fresh:
                shutil.rmtree(run, ignore_errors=True)
            return {"ok": False, "error": f"{src.name}: {e}"}
        (run / OWN).write_text(json.dumps({"source": str(src.resolve()), "measures": len(cs.measures),
                                           "voices": len(sung)}, ensure_ascii=False, indent=2), encoding="utf-8")
        (run / "final.txt").write_text(dest.name + "\n", encoding="utf-8")
        return {"ok": True, **self._summary(run)}

    def pick_lyrics(self) -> dict | None:
        res = self._window.create_file_dialog(webview.FileDialog.OPEN, file_types=("Texto (*.txt)",))
        if not res:
            return None
        p = Path(res[0])
        return {"path": str(p), "name": p.name}

    def suggest_lyrics(self, first_file: str) -> dict | None:
        """A .txt with the same name next to the score is used automatically."""
        p = Path(first_file).with_suffix(".txt")
        return {"path": str(p), "name": p.name} if p.is_file() else None

    def start(self, files: list[str], lyrics: str | None, title: str | None) -> dict:
        if self._busy:
            return {"ok": False, "error": "Ya hay una conversión en marcha."}
        paths = [Path(f) for f in files]
        if not paths:
            return {"ok": False, "error": "Primero elige la partitura."}
        if any(p.suffix.lower() == ".pdf" for p in paths) and len(paths) > 1:
            return {"ok": False, "error": "Un PDF ya trae todas sus páginas: elige solo el PDF, sin otras imágenes."}
        self._busy = True
        threading.Thread(target=self._run, args=(paths, lyrics, (title or "").strip() or None),
                         daemon=True).start()
        return {"ok": True}

    def open_result(self, run_dir: str, what: str) -> None:
        from ..pipeline import final_file
        from ..tools import find_musescore

        run = Path(run_dir)
        if what != "folder":
            self._fresh(run)
        if what == "folder":
            _open_path(run)
        elif what == "report":
            _open_path(run / "report" / "index.html")
        elif what in ("score", "digital"):
            xml = final_file(run)
            if xml and what == "digital":
                xml = xml.with_name(f"{xml.stem} (copia digital).musicxml")
            if not xml or not xml.exists():
                return
            ms = find_musescore(self._cfg)
            if ms:
                subprocess.Popen([str(ms), str(xml)])
            else:
                _open_path(xml)

    # ------------------------------------------------------------------ review (signs)
    def review_data(self, run_dir: str) -> dict:
        """Every measure with its crop and its signs, plus the warnings about jumps."""
        from ..model import corrections
        from ..pipeline import validate_run

        run = Path(run_dir)
        self._fresh(run)
        if not (run / "compases.json").exists():  # made before the review existed
            validate_run(run, self._cfg)
        measures = json.loads((run / "compases.json").read_text(encoding="utf-8"))
        for m in measures:
            m["thumb"] = _thumb(run / m.pop("crop"))
        info = json.loads((run / "validation.json").read_text(encoding="utf-8"))
        warnings = [{"index": i["measure"], "label": i.get("measure_label"), "message": i["message"]}
                    for i in info.get("issues", []) if i["rule"] == "repeticion"]
        return {"title": self._summary(run)["title"], "measures": measures, "warnings": warnings,
                "saved": corrections.load(run).get("marks", {}), "jumps": list(corrections.JUMPS)}

    def save_review(self, run_dir: str, changes: dict, rebuild: bool = False) -> dict:
        """Store the signs. Like the editor: saved at once; the score is rebuilt later (before it
        is shown or given out), or now with rebuild=True (onReviewDone)."""
        from ..model import corrections

        if self._busy:
            return {"ok": False, "error": "Ya hay una conversión en marcha."}
        run = Path(run_dir)
        data = corrections.load(run)
        for key, fields_ in (changes or {}).items():
            data["marks"][str(key)] = fields_
        corrections.save(run, data)
        if not rebuild:
            _mark_pending(run, "Signos guardados; falta rehacer la partitura.")
            return {"ok": True, "pending": True}
        return self.rebuild(run_dir, "onReviewDone")

    def _measure_meta(self, run: Path, index: int) -> dict | None:
        p = run / "notas.json"
        if not p.exists():
            from ..pipeline import validate_run
            validate_run(run, self._cfg)
        return next((m for m in json.loads(p.read_text(encoding="utf-8")) if m["index"] == index), None)

    def _render(self, meta: dict, voice: str, events: list) -> str | None:
        """One voice of one measure drawn on its own staff, from the window's note list."""
        from fractions import Fraction
        from types import SimpleNamespace

        from ..model.score import Event
        from ..output.render import render_voice_svg

        m = SimpleNamespace(number=meta["number"], key_fifths=meta["key"], time=tuple(meta["time"]),
                            pickup=meta["pickup"], bar_length=Fraction(meta["bar_length"]),
                            duration=Fraction(meta["duration"]))
        evs = [Event(Fraction(e["offset"]), Fraction(e["duration"]), e.get("pitch"), tie=e.get("tie"),
                     filled=bool(e.get("filled")), slur_cont=bool(e.get("slur")),
                     lyrics={1: (e["lyric"], e.get("syl") or "single")} if e.get("lyric") else {})
               for e in events]
        try:
            return render_voice_svg(m, voice, evs, self._cfg)
        except Exception:  # noqa: BLE001
            traceback.print_exc()
            return None

    def render_voice(self, run_dir: str, index: int, voice: str, events: list) -> str | None:
        meta = self._measure_meta(Path(run_dir), int(index))
        return self._render(meta, voice, events) if meta else None

    def playback_data(self, run_dir: str) -> dict:
        """The file for practice, ready to play: per voice, its notes in quarter notes from the
        start (tied notes joined into one sound), with the words; and every measure's start."""
        from ..model.score import VOICES, build_choral_score
        from ..pipeline import final_file

        run = Path(run_dir)
        self._fresh(run)
        path = final_file(run)
        if path is None:
            return {"ok": False, "error": "Todavía no hay partitura para escuchar."}
        cs = build_choral_score(path, slots=_slots(run))
        names = {v: {"name": n} for v, n in self._names(run).items()}
        measures, voices = [], {v: [] for v in VOICES}
        words = {v: [] for v in VOICES}
        t = 0.0
        tempo = None
        for m in cs.measures:
            length = float(m.bar_length)
            silent = not any(not e.is_rest for evs in m.voices.values() for e in evs)
            measures.append({"start": t, "length": length, "time": list(m.time), "number": m.number,
                             "silent": silent, "key": m.key_fifths})
            for st in m.staves:
                tempo = tempo or st.tempo
            for v in VOICES:
                notes = voices[v]
                for e in m.voices.get(v, []):
                    if e.is_rest or e.midi is None:
                        continue
                    start = t + float(e.offset)
                    if e.tie in ("stop", "continue") and notes and notes[-1]["midi"] == e.midi \
                            and abs(notes[-1]["start"] + notes[-1]["dur"] - start) < 1e-6:
                        notes[-1]["dur"] += float(e.duration)  # one sound across the tie
                    else:
                        notes.append({"start": start, "dur": float(e.duration), "midi": e.midi})
                        if e.slur_cont:   # under a slur, after its first note (the track's score draws it)
                            notes[-1]["slur"] = True
                    if 1 in e.lyrics:
                        words[v].append({"start": start, "text": e.lyrics[1][0], "syl": e.lyrics[1][1]})
            t += length
        # where each stanza starts: the first measure, and the first one with music after a silent one
        stanzas = [0] if measures else []
        for k in range(1, len(measures)):
            if measures[k - 1]["silent"] and not measures[k]["silent"]:
                stanzas.append(k)
        return {"ok": True, "title": self._summary(run)["title"], "tempo": tempo, "measures": measures,
                "key": cs.measures[0].key_fifths if cs.measures else 0,
                "stanzas": stanzas,
                "voices": [{"id": v, "name": names[v]["name"], "notes": voices[v], "words": words[v]}
                           for v in VOICES if v in (_slots(run) or VOICES)]}   # a duet/trio: only its voices

    # ------------------------------------------------------------------ editing the words
    def lyrics_text(self, run_dir: str) -> dict:
        """The words of every stanza as plain text: the user's file if there is one, else what
        the OCR read (syllables joined back into words), for the user to correct."""
        from ..pipeline import LYRICS_FILE, validate_run

        run = Path(run_dir)
        self._fresh(run)
        own = run / LYRICS_FILE
        if own.exists():
            return {"text": own.read_text(encoding="utf-8-sig"), "from_file": True,
                    "title": self._summary(run)["title"]}
        if not (run / "notas.json").exists() or "words" not in (run / "notas.json").read_text(encoding="utf-8")[:20000]:
            validate_run(run, self._cfg)
        measures = json.loads((run / "notas.json").read_text(encoding="utf-8"))
        lines = sorted({int(n) for m in measures for n in m.get("words", {})})
        blocks = []
        for n in lines:
            text = ""
            for m in measures:
                for _off, syl_text, syl in m.get("words", {}).get(str(n), []):
                    piece = syl_text.replace("‿", " ")
                    # as in the hymnal: «Cas-ti-llo fuer-te», a hyphen between the syllables of a word, so
                    # that it shows on which note each one goes and where a space is missing («fuer-te-nues-tro»)
                    joins = syl in ("begin", "middle") and not re.search(r"[.,;:!?»”)]$", piece)
                    text += piece + ("-" if joins else " ")
            text = " ".join(text.split())
            # one line per phrase, so that it reads like the hymnal
            text = re.sub(r"([;:.!?])\s*(?=[^\s.,;:!?)»”])", r"\1\n", text)
            text = re.sub(r",(?=\S)", ", ", text)
            blocks.append(f"{n}. {text}")
        return {"text": "\n\n".join(blocks), "from_file": False, "title": self._summary(run)["title"]}

    def save_lyrics(self, run_dir: str, text: str | None, rebuild: bool = False) -> dict:
        """Save the corrected words (None: back to what the OCR read). Like the editor: the score is
        rebuilt later, or now with rebuild=True (onLyricsDone)."""
        from ..pipeline import LYRICS_FILE

        if self._busy:
            return {"ok": False, "error": "Ya hay una conversión en marcha."}
        run = Path(run_dir)
        own = run / LYRICS_FILE
        if text is None:
            if own.exists():
                own.unlink()
        else:
            if not text.strip():
                return {"ok": False, "error": "La letra está vacía."}
            own.write_text(text.strip() + "\n", encoding="utf-8")
        if not rebuild:
            _mark_pending(run, "Letra guardada; falta rehacer la partitura.")
            return {"ok": True, "pending": True}
        return self.rebuild(run_dir, "onLyricsDone")

    # ------------------------------------------------------------------ words note by note
    def lyric_editor_data(self, run_dir: str) -> dict:
        """Every measure with the notes of the voice that carries the words and the words on
        them, stanza by stanza (as the score stands now)."""
        from ..pipeline import validate_run

        run = Path(run_dir)
        self._fresh(run)
        p = run / "notas.json"
        if not p.exists() or '"lyric_voice"' not in p.read_text(encoding="utf-8")[:50000]:
            validate_run(run, self._cfg)
        measures = json.loads(p.read_text(encoding="utf-8"))
        # the versions the readings gave, where they disagreed (to pick another one here too)
        versions = {}
        vp = run / "versiones.json"
        if vp.exists():
            for vm in json.loads(vp.read_text(encoding="utf-8")):
                versions[vm["index"]] = {v: [{"key": o["key"], "events": o.get("events", []), "votes": o["votes"],
                                              "total": o["total"], "chosen": o["chosen"], "edited": o.get("edited", False)}
                                             for o in info["options"] if not o.get("edited")]
                                         for v, info in vm["voices"].items()}
        signs = {}
        cp = run / "compases.json"
        if cp.exists():
            signs = {c["index"]: c.get("marks", {}) for c in json.loads(cp.read_text(encoding="utf-8"))}
        out = []
        for m in measures:
            lead = m.get("lyric_voice", "soprano")
            out.append({k: m[k] for k in ("index", "label", "number", "key", "time", "pickup", "bar_length", "duration")}
                       | {"voice": lead, "voices": m["voices"], "words": m.get("words", {}),
                          "vwords": m.get("vwords", {}), "own_words": m.get("own_words", False),
                          "marks": signs.get(m["index"], {}),
                          "versions": {v: o for v, o in versions.get(m["index"], {}).items() if len(o) > 1}})
        lines = max([int(n) for m in measures for n in m.get("words", {})] + [1])
        from ..model import corrections

        saved = corrections.load(run)
        return {"title": self._summary(run)["title"], "measures": out, "verses": lines,
                "voice_names": self._names(run), "doubtful": self._doubtful_indices(run),
                "structure": saved.get("structure") or [], "signatures": saved.get("signatures") or {},
                "generated": (saved.get("fill") or {}).get("voices") or [],
                "jumps": list(corrections.JUMPS)}

    def measure_thumb(self, run_dir: str, index: int) -> str | None:
        crop = Path(run_dir) / "report" / "img" / f"m{int(index):03d}.png"
        return _thumb(crop, width=1000) if crop.exists() else None

    def save_editor(self, run_dir: str, choices: dict, edits: dict, lyrics: dict, rebuild: bool = True,
                    rhythm: dict | None = None, voice_lyrics: dict | None = None, marks: dict | None = None) -> dict:
        """Everything the editor changed, at once: versions picked, notes fixed, words typed.
        rebuild=False only saves (instant): the score is rebuilt later, before it is shown or
        given out, or when the user asks."""
        from ..model import corrections

        if self._busy and rebuild:
            return {"ok": False, "error": "Ya hay una conversión en marcha."}
        run = Path(run_dir)
        data = corrections.load(run)
        for key, per_voice in (choices or {}).items():
            data.setdefault("voices", {}).setdefault(str(key), {}).update(per_voice)
        fixed = data.setdefault("edits", {})
        for key, per_voice in (edits or {}).items():
            for v, notes in per_voice.items():
                if notes:
                    fixed.setdefault(str(key), {})[v] = notes
                else:
                    fixed.get(str(key), {}).pop(v, None)
            if not fixed.get(str(key)):
                fixed.pop(str(key), None)
        moved = data.setdefault("rhythm", {})
        for idx, per_voice in (rhythm or {}).items():
            for v, rows in per_voice.items():
                moved.setdefault(str(idx), {})[v] = rows
                fixed.get(str(idx), {}).pop(v, None)  # the pitches travel with the rhythm now
        own = data.setdefault("voice_lyrics", {})
        for idx, per_voice in (voice_lyrics or {}).items():
            for v, lines in per_voice.items():
                for line, notes in lines.items():
                    own.setdefault(str(idx), {}).setdefault(v, {})[str(line)] = notes
        typed = data.setdefault("lyrics", {})
        for idx, lines in (lyrics or {}).items():
            for line, notes in lines.items():
                typed.setdefault(str(idx), {})[str(line)] = notes
        for idx, fields_ in (marks or {}).items():   # signs of a measure, set in the editor
            data["marks"][str(idx)] = {f: v for f, v in fields_.items() if f in corrections.EDITABLE}
        corrections.save(run, data)
        if not rebuild:
            _mark_pending(run, "Correcciones guardadas; falta rehacer la partitura.")
            return {"ok": True, "pending": True}
        return self.rebuild(run_dir)

    def measure_op(self, run_dir: str, op: str, at: int) -> dict:
        """Add a measure of rests at that place, or remove the measure there; the corrections saved
        for the other measures follow them. The score is rebuilt (onEditorDone)."""
        from ..model import corrections
        from ..model.structure import KEYED, rekey

        if self._busy:
            return {"ok": False, "error": "Ya hay una conversión en marcha."}
        run = Path(run_dir)
        count = len(json.loads((run / "notas.json").read_text(encoding="utf-8")))
        at = int(at)
        if op not in ("insert", "delete") or not (0 <= at <= count) or (op == "delete" and (at == count or count < 2)):
            return {"ok": False, "error": "Ese compás no existe."}
        data = corrections.load(run)
        entry = {"op": op, "at": at}
        if op == "delete":   # kept with the step, to give them back if it is undone
            entry["saved"] = {name: data[name][str(at)] for name in KEYED
                              if isinstance(data.get(name), dict) and str(at) in data[name]}
        rekey(data, entry)
        data.setdefault("structure", []).append(entry)
        corrections.save(run, data)
        (run / PENDING).unlink(missing_ok=True)
        return self.rebuild(run_dir)

    def join_candidates(self, run_dir: str) -> dict:
        """The measures whose singing fits in the silence of the measure before (never between chorus
        and verse, across a sign or a change of signature)."""
        from ..model.join import candidates

        run = Path(run_dir)
        self._fresh(run)
        measures = json.loads((run / "notas.json").read_text(encoding="utf-8"))
        marks = {}
        cp = run / "compases.json"
        if cp.exists():
            marks = {c["index"]: c.get("marks", {}) for c in json.loads(cp.read_text(encoding="utf-8"))}
        return {"ok": True, "pairs": candidates(measures, marks)}

    def join_measures(self, run_dir: str, indexes: list, as_new: bool = True) -> dict:
        """Join each measure k given with measure k+1 (the later ones first, so a chain of three
        becomes one when it fits). Saved as one step that «↶ Deshacer» takes back whole. Rebuilds.
        as_new (pedido del usuario): the joined score is a NEW hymn in the list, «<título> (compases
        juntados)»; the original stays as it was."""
        import time as _time

        from ..model import corrections
        from ..model.join import fits, join
        from ..model.structure import KEYED, rekey

        if self._busy:
            return {"ok": False, "error": "Ya hay una conversión en marcha."}
        run = Path(run_dir)
        self._fresh(run)
        if as_new:
            run = self._copy_run(run, "compases juntados")
        measures = json.loads((run / "notas.json").read_text(encoding="utf-8"))
        data = corrections.load(run)
        batch, done = f"j{int(_time.time() * 1000)}", []
        for k in sorted({int(i) for i in indexes}, reverse=True):
            if not (0 <= k < len(measures) - 1) or not fits(measures[k], measures[k + 1]):
                continue
            j = join(measures[k], measures[k + 1])
            entry = {"op": "delete", "at": k + 1, "batch": batch, "join": k,
                     "saved": {name: data[name][str(k + 1)] for name in KEYED
                               if isinstance(data.get(name), dict) and str(k + 1) in data[name]},
                     "before": {name: data[name][str(k)] for name in KEYED
                                if isinstance(data.get(name), dict) and str(k) in data[name]}}
            for name in ("rhythm", "edits", "lyrics", "voice_lyrics", "voices"):
                if isinstance(data.get(name), dict):
                    data[name].pop(str(k), None)
            data.setdefault("rhythm", {})[str(k)] = j["rhythm"]
            if j["lyrics"]:
                data.setdefault("lyrics", {})[str(k)] = j["lyrics"]
            if j["voice_lyrics"]:
                data.setdefault("voice_lyrics", {})[str(k)] = j["voice_lyrics"]
            rekey(data, entry)
            data.setdefault("structure", []).append(entry)
            measures[k:k + 2] = [j["measure"]]
            done.append(k)
        if not done:
            if as_new:
                shutil.rmtree(run, ignore_errors=True)
            return {"ok": False, "error": "Esos compases ya no caben juntos."}
        corrections.save(run, data)
        (run / PENDING).unlink(missing_ok=True)
        return self.rebuild(str(run)) | {"joined": len(done), "run_dir": str(run), "new": as_new}

    def _copy_run(self, run: Path, what: str) -> Path:
        """A copy of a hymn's folder as a new hymn, «<título> (<what>)», without what was saved from it
        (audio, video, MIDI, PDF, scores of one voice): those belong to the original."""
        import shutil

        from ..pipeline import TITLE_FILE

        title = f"{self._summary(run)['title']} ({what})"
        safe = re.sub(r'[\\/:*?"<>|]+', " ", title).strip()
        new = work_dir() / f"{safe}_{datetime.now():%Y%m%d_%H%M%S}"
        skip = {".musicxml", ".mxl", ".mp3", ".mp4", ".webm", ".mid", ".midi", ".pdf", ".m4a", ".wav"}

        def ignore(folder, names):
            if Path(folder) != run:
                return []
            return [n for n in names if Path(n).suffix.lower() in skip or " - " in n
                    or n in ("favorito.txt", HYMN_REVIEWED)]

        shutil.copytree(run, new, ignore=ignore)
        (new / TITLE_FILE).write_text(title, encoding="utf-8")
        return new

    def measure_undo(self, run_dir: str) -> dict:
        """Undo the last measure added or removed (with the corrections the removed one had); measures
        joined together come back all at once."""
        from ..model import corrections
        from ..model.structure import KEYED, rekey

        if self._busy:
            return {"ok": False, "error": "Ya hay una conversión en marcha."}
        run = Path(run_dir)
        data = corrections.load(run)
        ops = data.get("structure") or []
        if not ops:
            return {"ok": False, "error": "No hay cambios de compases que deshacer."}
        batch = ops[-1].get("batch")
        while ops:
            last = ops.pop()
            if last["op"] == "insert":
                rekey(data, {"op": "delete", "at": last["at"]})
            else:
                rekey(data, {"op": "insert", "at": last["at"]})
                for name, val in (last.get("saved") or {}).items():
                    data.setdefault(name, {})[str(last["at"])] = val
                if "join" in last:   # the measure that took the other one in: as it was
                    k = str(last["join"])
                    for name in KEYED:
                        if isinstance(data.get(name), dict):
                            data[name].pop(k, None)
                    for name, val in (last.get("before") or {}).items():
                        data.setdefault(name, {})[k] = val
            if not batch or not ops or ops[-1].get("batch") != batch:
                break
        corrections.save(run, data)
        return self.rebuild(run_dir)

    def set_signature(self, run_dir: str, index: int, time: list | None, key: int | None, scope: str = "run") -> dict:
        """The time and/or key signature from that measure ("run": until the reading changes;
        "one": that measure only). None for both = back to what was read. Rebuilds."""
        from ..model import corrections

        if self._busy:
            return {"ok": False, "error": "Ya hay una conversión en marcha."}
        run = Path(run_dir)
        data = corrections.load(run)
        sigs = data.setdefault("signatures", {})
        entry = {"scope": "one" if scope == "one" else "run"}
        if time:
            entry["time"] = [int(time[0]), int(time[1])]
        if key is not None:
            entry["key"] = int(key)
        if "time" in entry or "key" in entry:
            sigs[str(int(index))] = entry
        else:
            sigs.pop(str(int(index)), None)
        corrections.save(run, data)
        return self.rebuild(run_dir)

    # ------------------------------------------------------------------ completing the voices of a solo / duet / trio
    def fill_info(self, run_dir: str) -> dict:
        """Which voices to complete: the empty ones and the ones that only copy a voice above (as the score
        stands now), the ones Coralis already made, and the voices' names."""
        from ..model import corrections
        from ..model.score import VOICES

        run = Path(run_dir)
        self._fresh(run)
        fill = corrections.load(run).get("fill") or {}
        notes = json.loads((run / "notas.json").read_text(encoding="utf-8"))
        att = {v: {(m["index"], e["offset"], e["pitch"]) for m in notes for e in m["voices"].get(v, [])
                   if e["pitch"] and e.get("tie") not in ("stop", "continue")} for v in VOICES}
        top = next((v for v in VOICES if att[v]), None)
        suggested = {}
        for k, v in enumerate(VOICES):
            if v == top or v in (fill.get("voices") or []):
                continue
            if not att[v]:
                suggested[v] = "vacía"
            elif any(att[w] and len(att[v] & att[w]) >= 0.85 * len(att[v]) for w in VOICES[:k]):
                suggested[v] = "copia la melodía" if top in VOICES[:k] and len(att[v] & att[top]) >= 0.85 * len(att[v])                     else "copia otra voz"
        from music21 import pitch as m21pitch

        from ..model.fill_voices import ENSEMBLES, FOR_MEN, FOR_WOMEN
        tune = sorted(m21pitch.Pitch(p).midi for _, _, p in att[top]) if top else []
        from ..pipeline import quick_men
        men = quick_men(run) or bool(tune and tune[len(tune) // 2] < 62)
        ensembles = {k: {"slots": list(e["slots"]), "names": list(e["names"])} for k, e in ENSEMBLES.items()}
        return {"names": self._names(run), "melody": top, "suggested": suggested, "tune_men": men,
                "ensembles": ensembles, "for_women": list(FOR_WOMEN), "for_men": list(FOR_MEN),
                "generated": fill.get("voices") or [], "mode": fill.get("mode", "auto"),
                "group": fill.get("group", "auto"), "men": (run / "hombres.txt").exists(),
                "custom": (run / "voces.json").exists(),
                "minor": fill.get("minor")}

    def fill_voices(self, run_dir: str, voices: list, mode: str = "auto", group: str = "auto") -> dict:
        """Make the chosen voices (they replace what those voices had; «Quitar» gives it back). Rebuilds
        the score (onEditorDone)."""
        from ..model import corrections
        from ..model.score import VOICES

        if self._busy:
            return {"ok": False, "error": "Ya hay una conversión en marcha."}
        from ..model.fill_voices import ENSEMBLES

        voices = [v for v in VOICES if v in (voices or [])]
        if not voices:
            return {"ok": False, "error": "Elige al menos una voz."}
        run = Path(run_dir)
        data = corrections.load(run)
        if data.get("fill"):
            _unfill(data)
        data["fill"] = {"voices": voices, "mode": mode if mode in ("auto", "mayor", "menor") else "auto",
                        "group": group if group in ENSEMBLES else "auto", "pending": True}
        corrections.save(run, data)
        (run / PENDING).unlink(missing_ok=True)
        return self.rebuild(run_dir)

    def unfill(self, run_dir: str) -> dict:
        """Take the voices Coralis made away: those voices are as before (and the fixes made on them go)."""
        from ..model import corrections

        if self._busy:
            return {"ok": False, "error": "Ya hay una conversión en marcha."}
        run = Path(run_dir)
        data = corrections.load(run)
        if not data.get("fill"):
            return {"ok": False, "error": "Este himno no tiene voces generadas."}
        _unfill(data)
        corrections.save(run, data)
        (run / PENDING).unlink(missing_ok=True)
        return self.rebuild(run_dir)

    def rebuild(self, run_dir: str, callback: str = "onEditorDone") -> dict:
        if self._busy:
            return {"ok": False, "error": "Ya hay una conversión en marcha."}
        if callback not in ("onEditorDone", "onReviewDone", "onLyricsDone"):
            callback = "onEditorDone"
        self._busy = True
        threading.Thread(target=self._revalidate, args=(Path(run_dir), callback), daemon=True).start()
        return {"ok": True}

    def _names(self, run: Path) -> dict:
        from ..pipeline import voice_names

        return voice_names(run, self._cfg)

    def _cfg_for(self, run: Path) -> dict:
        from ..pipeline import cfg_for

        return cfg_for(run, self._cfg)

    def _doubtful_indices(self, run: Path) -> list[int]:
        """The measures still doubtful (by index), to jump from one to the next in the editor."""
        try:
            info = json.loads((run / "validation.json").read_text(encoding="utf-8"))
            labels = {str(x) for x in info.get("doubtful_measures", [])}
            notes = json.loads((run / "notas.json").read_text(encoding="utf-8"))
            return [m["index"] for m in notes if str(m["label"]) in labels]
        except (OSError, ValueError):
            return []

    def voice_names(self, run_dir: str | None = None) -> list[dict]:
        from ..model.score import VOICES

        names = self._names(Path(run_dir)) if run_dir else {v: p["name"] for v, p in self._cfg["output"]["parts"].items()}
        return [{"id": v, "name": names[v]} for v in VOICES]

    def set_voice_names(self, run_dir: str, names: dict) -> dict:
        """Rename the voices of this hymn; every file and screen uses the new names."""
        from ..pipeline import NAMES_FILE

        run = Path(run_dir)
        default = {v: p["name"] for v, p in self._cfg["output"]["parts"].items()}
        clean = {v: str(n).strip() for v, n in (names or {}).items() if v in default and str(n).strip()}
        if all(clean.get(v, default[v]) == default[v] for v in default):
            (run / NAMES_FILE).unlink(missing_ok=True)
        else:
            (run / NAMES_FILE).write_text(json.dumps(clean, ensure_ascii=False, indent=2), encoding="utf-8")
        _mark_pending(run, "Nombres de las voces cambiados; falta rehacer la partitura.")
        return {"ok": True, "names": self._names(run)}

    def export_voice(self, run_dir: str, voice: str | None, semitones: int = 0) -> dict:
        """A MusicXML with one voice only (with its words, every stanza), or with the four
        (voice None), in the hymn's folder; raised or lowered by some semitones if asked."""
        prep = self._export_score(run_dir, voice, semitones)
        if not prep["ok"]:
            return prep
        dest = _free_name(prep["run"], prep["stem"], "musicxml")
        prep["score"].write("musicxml", fp=str(dest))
        return {"ok": True, "path": str(dest), "folder": str(dest.parent)}

    def export_midi(self, run_dir: str, voice: str | None, semitones: int = 0, tempo: float | None = None) -> dict:
        """A MIDI file (one track per voice) at the speed the player has, in the hymn's folder."""
        from music21 import duration, instrument, tempo as m21tempo

        prep = self._export_score(run_dir, voice, semitones)
        if not prep["ok"]:
            return prep
        score = prep["score"]
        for part in score.parts:   # each track named after its voice, with a piano sound
            inst = instrument.Piano()
            inst.partName = inst.instrumentName = part.partName
            part.insert(0, inst)
        if tempo:
            first = score.parts[0].getElementsByClass("Measure").first() if score.parts else None
            if first is not None:
                for mm in first.getElementsByClass(m21tempo.MetronomeMark):
                    first.remove(mm)
                (n, d) = prep["time"]
                beat = 1.5 if d == 8 and n % 3 == 0 and n > 3 else 4 / d
                first.insert(0, m21tempo.MetronomeMark(number=float(tempo), referent=duration.Duration(beat)))
        dest = _free_name(prep["run"], prep["stem"], "mid")
        score.write("midi", fp=str(dest))
        return {"ok": True, "path": str(dest), "folder": str(dest.parent)}

    # ------------------------------------------------------------------ accompaniment track («Crear pista»)
    def accomp_playback(self, run_dir: str, opts: dict | None = None) -> dict:
        """The player's data plus one more voice, «piano»: the accompaniment made from the hymn's
        harmony (style, introduction, interludes), and how many measures are still doubtful."""
        from ..accompaniment import CHARACTERS, SHORT, STYLES, TEXTURES, accompany

        opts = dict(opts or {})
        version = opts.pop("version", None)
        if version:   # a version saved by name: exactly as it was saved (the notes themselves, not remade)
            v = self._track_versions(Path(run_dir)).get(version)
            if v is None:
                return {"ok": False, "error": f"No encontré la versión «{version}»."}
            out = v["data"]
            out["accomp"].update(version=version, version_saved=v.get("saved"), mix=v.get("mix") or {})
            out["accomp"]["doubtful"] = len(self._summary(Path(run_dir))["doubtful"])
            return out
        data = self.playback_data(run_dir)
        if not data.get("ok"):
            return data
        # what was set for this hymn (variant, ending, silences, opening) lives in its folder, so it is
        # still there after closing Coralis; a change made in the player is written back
        saved_file = Path(run_dir) / TRACK
        try:
            saved = json.loads(saved_file.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            saved = {}
        # «Para mi voz», the singer plays the guitar: a track that only supports (`_support_only`), made
        # from these options alone, whatever was set for this hymn's own track
        support = bool(opts.pop("support", False))
        if support:
            saved = {}
        recommended = None
        if opts.get("style") == "auto":   # «✨ Recomendado»: chosen by the rules for this hymn (`recommend`)
            from ..accompaniment import recommend
            if saved:   # a track already made: as it was left (tracks made before this kept no style: arpegio)
                opts["style"] = saved.get("style") or "arpegio"
            else:   # the first time: everything the rules chose, kept in its folder
                rec = recommend(data)
                melody = bool(opts.get("melody"))
                opts.update({k: v for k, v in rec["opts"].items() if k not in ("lead", "extras")})
                opts["melody"] = melody or bool(rec["opts"].get("melody"))
                recommended = rec
                keep = {k: opts[k] for k in TRACK_KEYS if k in opts}
                keep["style"] = opts["style"]
                saved_file.write_text(json.dumps(keep, ensure_ascii=False), encoding="utf-8")
                saved = keep
        if opts.pop("save", False):
            keep = {k: opts[k] for k in TRACK_KEYS if k in opts}
            if opts.get("style") and opts["style"] != "auto":
                keep["style"] = opts["style"]
            if keep != saved:
                saved_file.write_text(json.dumps(keep, ensure_ascii=False), encoding="utf-8")
        else:
            picked = opts.pop("pick_inst", False)   # instruments chosen on the «Crear pista» screen
            for k in TRACK_KEYS:
                if k in saved and not (picked and k in ("lead", "extras")):
                    opts[k] = saved[k]
            if picked and saved and (saved.get("lead"), saved.get("extras")) != (opts.get("lead"), opts.get("extras")):
                saved.update(lead=opts.get("lead"), extras=opts.get("extras"))
                saved_file.write_text(json.dumps(saved, ensure_ascii=False), encoding="utf-8")
        out = accompany(data, opts.get("style", "arpegio"), bool(opts.get("intro", True)),
                        bool(opts.get("interludes", True)), int(opts.get("gap", 1) or 1),
                        bool(opts.get("prep", True)), bool(opts.get("key_prep", True)),
                        bool(opts.get("melody", False)), int(opts.get("variant", 1) or 1),
                        str(opts.get("ending", "amen")), opts.get("mute") or [], opts.get("acapella") or [],
                        str(opts.get("opening", "suave")), opts.get("sections") or [],
                        opts.get("between") or {}, starts=opts.get("starts"),
                        walk=bool(opts.get("walk", True)), grow=bool(opts.get("grow", True)),
                        fills=("negras" if opts.get("fills") == "negras" else bool(opts.get("fills", True))), rit=bool(opts.get("rit", True)),
                        colors=bool(opts.get("colors", True)), sus=bool(opts.get("sus", True)),
                        modulate=int(opts.get("modulate", 0) or 0),
                        lead=str(opts.get("lead") or "piano"), extras=list(opts.get("extras") or []),
                        passing=int(opts.get("passing", 0) or 0), descant=bool(opts.get("descant", False)),
                        stagger=bool(opts.get("stagger", False)), wide=bool(opts.get("wide", False)),
                        climb=bool(opts.get("climb", False)), figures=bool(opts.get("figures", False)), parts=bool(opts.get("parts", False)), cad64=bool(opts.get("cad64", False)), clean=bool(opts.get("clean", False)), mode=str(opts.get("mode") or "auto"), picardy=bool(opts.get("picardy", False)), seconds=bool(opts.get("seconds", False)), move=opts.get("move", False), mod_way=str(opts.get("mod_way") or "baja"), intro_kind=str(opts.get("intro_kind") or "frase"),
                        entry=opts.get("entry"), final=opts.get("final"),
                        dyn=str(opts.get("dyn") or ""), dyn_stanzas=opts.get("dyn_stanzas") or {}, relay=bool(opts.get("relay", False)),
                        where=opts.get("where") if isinstance(opts.get("where"), dict) else {},
                        acapella_phrase=str(opts.get("acapella_phrase") or ""))
        if support:
            _support_only(out)
        out["accomp"].update(mute=opts.get("mute") or [], acapella=opts.get("acapella") or [])
        out["accomp"]["interludes_on"] = bool(opts.get("interludes", True))   # (out «interludes» = how many)
        if recommended:
            out["accomp"]["recommended"] = {"why": recommended["why"], "character": recommended["character"],
                                            "opts": recommended["opts"]}
        out["accomp"]["label"] = STYLES[out["accomp"]["style"]]
        out["accomp"]["short"] = SHORT[out["accomp"]["style"]]
        out["accomp"]["doubtful"] = len(self._summary(Path(run_dir))["doubtful"])
        out["styles"] = STYLES
        out["textures"], out["characters"] = TEXTURES, CHARACTERS
        from ..accompaniment import DYN_PLANS, LEVEL_NAMES, SECTION_DYNAMICS
        out["dyn_plans"], out["levels"], out["section_dynamics"] = DYN_PLANS, LEVEL_NAMES, SECTION_DYNAMICS
        from ..accompaniment import EXTRA_GROUPS, EXTRA_HINTS, EXTRAS, WHERE
        out["where_modes"] = WHERE
        out["extras_info"] = [{"group": g, "items": [{"id": x, "name": EXTRAS[x], "hint": EXTRA_HINTS.get(x, "")} for x in xs]}
                              for g, xs in EXTRA_GROUPS]
        return out

    def accomp_recommend(self, run_dir: str) -> dict:
        """What the rules recommend for this hymn's track (`accompaniment.recommend`), and why."""
        from ..accompaniment import recommend
        data = self.playback_data(run_dir)
        if not data.get("ok"):
            return data
        rec = recommend(data)
        return {"ok": True, **rec}

    # ---------------------------------------------------------------- versions of a track, by name
    def _track_versions(self, run: Path) -> dict:
        try:
            return json.loads((run / TRACK_VERSIONS).read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return {}

    def accomp_versions(self, run_dir: str) -> list[dict]:
        """The versions of this hymn's track saved by name, oldest first."""
        vs = self._track_versions(Path(run_dir))
        return sorted(({"name": k, "saved": v.get("saved", ""), "label": v["data"]["accomp"].get("label", "")}
                       for k, v in vs.items()), key=lambda v: v["saved"])

    def accomp_save_version(self, run_dir: str, name: str, opts: dict, mix: dict | None = None) -> dict:
        """The track as it sounds now, kept by name: its settings, the mix and the notes themselves, so
        it sounds the same later even if Coralis changes how it makes tracks."""
        name = " ".join(str(name or "").split())[:60]
        if not name:
            return {"ok": False, "error": "Escribe un nombre para la versión."}
        opts = {k: v for k, v in dict(opts or {}).items() if k not in ("save", "version", "pick_inst")}
        data = self.accomp_playback(run_dir, opts)
        if not data.get("ok"):
            return data
        for k in ("version", "version_saved", "mix"):
            data["accomp"].pop(k, None)
        run = Path(run_dir)
        vs = self._track_versions(run)
        vs[name] = {"saved": datetime.now().isoformat(timespec="minutes"), "opts": opts, "mix": mix or {},
                    "data": data}
        (run / TRACK_VERSIONS).write_text(json.dumps(vs, ensure_ascii=False), encoding="utf-8")
        return {"ok": True, "name": name}

    def accomp_delete_version(self, run_dir: str, name: str) -> dict:
        run = Path(run_dir)
        vs = self._track_versions(run)
        if vs.pop(name, None) is None:
            return {"ok": False}
        (run / TRACK_VERSIONS).write_text(json.dumps(vs, ensure_ascii=False), encoding="utf-8")
        return {"ok": True}

    def accomp_score_pages(self, run_dir: str, opts: dict, semitones: int = 0, choir_layout: str = "4") -> dict:
        """The track's score (the choir with its words over the piano) drawn as pages to follow while
        it plays, measure by measure as the player has them. `choir_layout`: "4" a staff per voice,
        "2" as in the hymnal (soprano and alto in treble clef, baritone and bass in bass clef)."""
        from ..accompaniment import to_score

        data = self.accomp_playback(run_dir, opts)
        if not data.get("ok"):
            return data
        semitones = max(-12, min(12, int(semitones or 0)))
        lay = str(choir_layout)   # "0": the track alone, without the choir
        score = to_score(data, f"{data['title']} ({'coro y piano' if lay != '0' else 'pista'})", semitones,
                         choir=lay != "0", layout_="2" if lay == "2" else "4")
        return self._pages(score, f"{data['title']} - pista {data['accomp']['short']}")

    def accomp_export(self, run_dir: str, opts: dict, kind: str, semitones: int = 0,
                      tempo: float | None = None, mix: dict | None = None) -> dict:
        """The track saved in the hymn's folder: «midi» (the piano and the guide voices that sound,
        with their volume) or «xml» (the piano part as a two-staff score)."""
        from ..accompaniment import to_midi, to_score
        from ..model.transpose import shift_label

        data = self.accomp_playback(run_dir, opts)
        if not data.get("ok"):
            return data
        run = Path(run_dir)
        semitones = max(-12, min(12, int(semitones or 0)))
        named = f" ({data['accomp']['version']})" if data["accomp"].get("version") else ""
        stem = f"{data['title']} - pista {data['accomp']['short']}{named}{shift_label(semitones)}"
        if kind == "midi":
            dest = _free_name(run, stem, "mid")
            dest.write_bytes(to_midi(data, mix or {"piano": 1.0}, tempo or data.get("tempo") or 80, semitones))
        else:
            choir = kind in ("xmlchoir", "xmlchoir2")   # the choir in 4 staves, or in 2 as in the hymnal
            dest = _free_name(run, f"{stem} (partitura{' con el coro' if choir else ''})", "musicxml")
            to_score(data, f"{data['title']} ({'coro y piano' if choir else 'pista de piano'})", semitones,
                     choir, "2" if kind == "xmlchoir2" else "4").write("musicxml", fp=str(dest))
        return {"ok": True, "path": str(dest), "folder": str(dest.parent)}

    def score_pages(self, run_dir: str, voice: str | None = None, semitones: int = 0) -> dict:
        """The file for practice drawn as A4 pages (Verovio SVG), to follow it while it plays and to
        print it. With what sounds when: per measure (in order), [measure, quarter notes from its
        start, notes that start, notes that end] (ids of the drawing)."""
        prep = self._export_score(run_dir, voice, semitones)
        if not prep["ok"]:
            return prep
        return self._pages(prep["score"], prep["stem"])

    def _pages(self, score, name: str) -> dict:
        import verovio

        from ..model.export import to_musicxml_string

        verovio.enableLog(verovio.LOG_ERROR)
        tk = verovio.toolkit(False)   # in a thread: without its fonts, then pointed to them
        tk.setResourcePath(str(Path(verovio.__file__).parent / "data"))
        tk.setOptions({"pageWidth": 2100, "pageHeight": 2970, "scale": 40, "breaks": "auto",
                       "header": "auto", "footer": "auto", "svgViewBox": True,
                       "pageMarginTop": 80, "pageMarginBottom": 80, "pageMarginLeft": 100, "pageMarginRight": 100})
        if not tk.loadData(to_musicxml_string(score)):
            return {"ok": False, "error": "No se pudo dibujar la partitura."}
        pages = [tk.renderToSVG(i + 1) for i in range(tk.getPageCount())]
        order = {mid: k for k, mid in enumerate(m for s in pages for m in re.findall(r'<g id="([^"]+)" class="measure', s))}
        tm = tk.renderToTimemap({"includeMeasures": True, "includeRests": False})
        if isinstance(tm, str):
            tm = json.loads(tm)
        events, k, start = [], 0, 0.0
        for e in tm:
            if "measureOn" in e and e["measureOn"] in order:
                k, start = order[e["measureOn"]], float(e["qstamp"])
            if e.get("on") or e.get("off"):
                events.append([k, round(float(e["qstamp"]) - start, 6), e.get("on", []), e.get("off", [])])
        return {"ok": True, "pages": pages, "events": events, "measures": len(order), "name": name}

    def learn_example(self, spec: dict) -> dict:
        """«Aprende»: a short example written in tinyNotation (c4 = middle C, quarter note; c'8 an
        octave up, eighth; r4 rest; c4_ma a syllable), drawn on its staff, with its notes to play:
        {"svg", "notes": [[offset in quarters, duration, midi], ...]}."""
        with _LEARN_LOCK:   # the page asks for several at once: one at a time (see `main`)
            return self._learn_example(spec)

    def _learn_example(self, spec: dict) -> dict:
        try:
            import verovio
            from music21 import clef, converter, key, meter, stream

            from ..model.export import to_musicxml_string

            time = spec.get("time")
            part = converter.parse("tinyNotation: " + (f"{time} " if time else "4/4 ") + spec.get("tiny", ""))
            measures = list(part.getElementsByClass(stream.Measure))
            if measures:
                first = measures[0]
                for c in list(first.getElementsByClass(clef.Clef)):
                    first.remove(c)
                first.insert(0, {"F": clef.BassClef, "G8": clef.Treble8vbClef}.get(spec.get("clef"), clef.TrebleClef)())
                if spec.get("key"):
                    first.insert(0, key.KeySignature(int(spec["key"])))
                if not time:   # a note or two, no meter to show
                    for ts in list(first.getElementsByClass(meter.TimeSignature)):
                        ts.style.hideObjectOnPrint = True
            notes = []
            for n in part.recurse().notes:
                off = float(n.getOffsetInHierarchy(part))
                for p in getattr(n, "pitches", [n.pitch]):
                    notes.append([off, float(n.quarterLength), int(p.midi)])
            if hasattr(verovio, "enableLog"):   # (only to keep its warnings quiet)
                verovio.enableLog(verovio.LOG_ERROR)
            tk = verovio.toolkit(False)
            tk.setResourcePath(str(Path(verovio.__file__).parent / "data"))
            tk.setOptions({"adjustPageHeight": True, "adjustPageWidth": True, "breaks": "none", "header": "none",
                           "footer": "none", "svgViewBox": True, "scale": int(spec.get("scale", 45)),
                           "pageMarginLeft": 20, "pageMarginRight": 20, "pageMarginTop": 10, "pageMarginBottom": 10})
            if not tk.loadData(to_musicxml_string(stream.Score([part]))):
                return {"ok": False, "error": "No se pudo dibujar el ejemplo."}
            return {"ok": True, "svg": tk.renderToSVG(1), "notes": notes}
        except Exception as e:  # noqa: BLE001
            traceback.print_exc()
            return {"ok": False, "error": f"No se pudo dibujar el ejemplo: {e}"}

    def pdf_begin(self, run_dir: str) -> str:
        """Start receiving the pages of a PDF (each one a picture of an A4 page)."""
        folder = tempfile.mkdtemp(prefix="coralis-pdf-")
        self._pdfs = getattr(self, "_pdfs", set()) | {folder}
        return folder

    def pdf_page(self, token: str, jpeg_b64: str) -> bool:
        import base64

        if token not in getattr(self, "_pdfs", set()):
            return False
        n = len(list(Path(token).glob("*.jpg")))
        (Path(token) / f"{n:04d}.jpg").write_bytes(base64.b64decode(jpeg_b64))
        return True

    def pdf_end(self, token: str, run_dir: str, name: str) -> dict:
        """Join the pages into an A4 PDF, in the hymn's folder."""
        import pypdfium2 as pdfium

        if token not in getattr(self, "_pdfs", set()):
            return {"ok": False, "error": "No se encontraron las páginas."}
        self._pdfs.discard(token)
        files = sorted(Path(token).glob("*.jpg"))
        try:
            if not files:
                return {"ok": False, "error": "No llegó ninguna página."}
            dest = _free_name(Path(run_dir), name, "pdf")
            w, h = 595.28, 841.89   # A4 in points
            pdf = pdfium.PdfDocument.new()
            for f in files:
                page = pdf.new_page(w, h)
                img = pdfium.PdfImage.new(pdf)
                img.load_jpeg(str(f), inline=True)
                img.set_matrix(pdfium.PdfMatrix().scale(w, h))
                page.insert_obj(img)
                page.gen_content()
            pdf.save(str(dest))
            pdf.close()
            return {"ok": True, "path": str(dest), "folder": str(dest.parent)}
        finally:
            shutil.rmtree(token, ignore_errors=True)

    def pdf_cancel(self, token: str) -> None:
        if token in getattr(self, "_pdfs", set()):
            self._pdfs.discard(token)
            shutil.rmtree(token, ignore_errors=True)

    def _export_score(self, run_dir: str, voice: str | None, semitones: int) -> dict:
        from ..model.export import to_music21
        from ..model.score import VOICES, build_choral_score
        from ..model.transpose import shift_label, transpose_score
        from ..pipeline import final_file

        if voice is not None and voice not in VOICES:
            return {"ok": False, "error": "Esa voz no existe."}
        run = Path(run_dir)
        self._fresh(run)
        path = final_file(run)
        if path is None:
            return {"ok": False, "error": "Todavía no hay partitura."}
        semitones = max(-12, min(12, int(semitones or 0)))
        cs = transpose_score(build_choral_score(path, slots=_slots(run)), semitones)
        score = to_music21(cs, self._cfg_for(run))
        if voice is not None:
            for part in list(score.parts):
                if part.id != voice:
                    score.remove(part)
        who = self._names(run)[voice] if voice else "4 voces"
        return {"ok": True, "run": run, "score": score, "stem": f"{path.stem} - {who}{shift_label(semitones)}",
                "time": cs.measures[0].time if cs.measures else (4, 4)}

    def video_staves(self, run_dir: str, voice: str, semitones: int = 0) -> list:
        """Each measure of the file for practice, one voice, drawn on its own staff (for the video)."""
        from ..model.score import VOICES, build_choral_score
        from ..model.transpose import transpose_score
        from ..output.render import render_voice_svg
        from ..pipeline import final_file

        if voice not in VOICES:
            return []
        run = Path(run_dir)
        self._fresh(run)
        path = final_file(run)
        if path is None:
            return []
        out = []
        cs = transpose_score(build_choral_score(path, slots=_slots(run)), max(-12, min(12, int(semitones or 0))))
        for m in cs.measures:
            evs = [e for e in m.voices.get(voice, []) if e.duration > 0]
            for e in evs:
                e.lyrics = {}   # the words are shown big, apart
            if not any(not e.is_rest for e in evs):
                out.append(None)
                continue
            try:
                svg = render_voice_svg(m, voice, evs, self._cfg)
            except Exception:  # noqa: BLE001  (a measure that cannot be drawn: no staff there)
                out.append(None)
                continue
            # where each note head is drawn (in the units of the drawing), to light the one that sounds
            out.append({"svg": svg, "heads": _note_heads(svg),
                        "notes": [[float(e.offset), float(e.duration)] for e in evs if not e.is_rest]})
        return out

    def video_begin(self, run_dir: str) -> str:
        """Start receiving a video, piece by piece. Returns a token (the temporary file)."""
        import tempfile

        fd, path = tempfile.mkstemp(prefix="coralis-video-", suffix=".part")
        os.close(fd)
        self._videos = getattr(self, "_videos", set()) | {path}
        return path

    def video_chunk(self, token: str, data_b64: str) -> bool:
        import base64

        if token not in getattr(self, "_videos", set()):
            return False
        try:
            data = base64.b64decode(data_b64)
        except ValueError:
            traceback.print_exc()
            return False
        with open(token, "ab") as f:
            f.write(data)
        return True

    def video_end(self, token: str, run_dir: str, name: str, ext: str, folder: str | None = None) -> dict:
        """The video is complete: ask where to keep it (or put it in the folder chosen for several)."""
        import shutil

        if token not in getattr(self, "_videos", set()):
            return {"ok": False, "error": "No se encontró el video."}
        self._videos.discard(token)
        ext = ext if ext in ("mp4", "webm") else "mp4"
        dest = _free_name(Path(folder) if folder and Path(folder).is_dir() else Path(run_dir), name, ext)
        shutil.move(token, dest)
        share = None
        if True:   # a copy for WhatsApp and phones, in the background (onShareVideo)
            from .share_video import ffmpeg, share_name

            if ffmpeg():
                share = str(share_name(dest))
                threading.Thread(target=self._share_copy, args=(dest,), daemon=True).start()
        return {"ok": True, "path": str(dest), "folder": str(dest.parent), "share": share}

    def _share_copy(self, video: Path) -> None:
        from .share_video import make_share_copy

        lock = self.__dict__.setdefault("_share_lock", threading.Lock())
        with lock:   # one at a time (a video for each voice comes one after another)
            try:
                out = make_share_copy(video)
            except Exception:  # noqa: BLE001
                traceback.print_exc()
                out = None
        self._js("onShareVideo", {"ok": out is not None, "path": str(out or ""), "video": str(video)})

    def video_cancel(self, token: str) -> None:
        if token in getattr(self, "_videos", set()):
            self._videos.discard(token)
            Path(token).unlink(missing_ok=True)

    # ------------------------------------------------------------------ recording what the window shows («⏺ Grabar»)
    def screen_record_start(self, run_dir: str | None, title: str | None = None) -> dict:
        """Start recording Coralis' window as the user sees it, with its sound, until screen_record_stop.
        Into the open hymn's folder, or Documentos/Coralis/Grabaciones."""
        from . import recorder

        if not recorder.supported():
            return {"ok": False, "error": "Grabar la pantalla dentro de Coralis por ahora solo funciona en Mac "
                                          "(macOS 15 o más nuevo)."}
        if not recorder.has_permission():
            recorder.ask_permission()
            return {"ok": False, "permission": True,
                    "error": "macOS necesita tu permiso para grabar. En Ajustes del Sistema → Privacidad y seguridad → "
                             "Grabación de pantalla, activa Coralis; luego cierra Coralis y ábrelo otra vez."}
        folder = Path(run_dir) if run_dir and Path(run_dir).is_dir() else work_dir() / "Grabaciones"
        folder.mkdir(parents=True, exist_ok=True)
        dest = _free_name(folder, f"Grabación - {title or 'Coralis'} {datetime.now():%Y-%m-%d %H.%M}", "mp4")
        self._rec = getattr(self, "_rec", None) or recorder.WindowRecorder()
        try:
            self._rec.start(str(dest))
        except Exception as e:  # noqa: BLE001  (say what happened, never leave it half started)
            traceback.print_exc()
            self._rec = None
            return {"ok": False, "error": str(e)}
        return {"ok": True, "path": str(dest)}

    def screen_record_stop(self) -> dict:
        rec = getattr(self, "_rec", None)
        if rec is None or not rec.recording:
            return {"ok": False, "error": "No se estaba grabando."}
        try:
            path = Path(rec.stop())
        except Exception as e:  # noqa: BLE001
            traceback.print_exc()
            return {"ok": False, "error": str(e)}
        finally:
            self._rec = None
        if not path.exists() or path.stat().st_size == 0:
            return {"ok": False, "error": "La grabación quedó vacía."}
        return {"ok": True, "path": str(path), "folder": str(path.parent)}

    def screen_record_supported(self) -> bool:
        from . import recorder
        return recorder.supported()

    # ------------------------------------------------------------------ «Para mi voz»
    def my_voice_options(self, run_dir: str, voice: str) -> dict:
        """What a singer of this kind of voice (soprano … bajo) can sing of the hymn, best first."""
        from .. import my_voice as mv

        data = self.playback_data(run_dir)
        if not data.get("ok"):
            return data
        low, high = mv.range_of(voice)
        opts = mv.options(data, low, high)
        return {"ok": True, "title": data["title"], "options": [
            {k: o[k] for k in ("id", "label", "fit", "low", "high", "shift", "best")} for o in opts]}

    def _mine_base(self, run_dir: str, accomp: str, guitar: bool, simple: bool, track_opts: dict | None = None):
        """What «Para mi voz» plays under the part(s): (data, track opts, guitar strums), as
        `my_voice_playback` describes `accomp` and `guitar`; or (error dict, None, None).
        `track_opts`: the track as the user just adjusted it in the player (saved as the hymn's track)."""
        from .. import my_voice as mv

        track = None
        if accomp == "pista" and track_opts:
            track = {k: v for k, v in track_opts.items() if k not in ("version", "save")} | {"save": True}
        elif accomp == "pista":
            if (Path(run_dir) / TRACK).exists():
                track = {"style": "auto"}   # the hymn's own track, as it was left (nothing is written)
            else:
                from ..accompaniment import recommend
                base = self.playback_data(run_dir)
                if not base.get("ok"):
                    return base, None, None
                track = {k: v for k, v in recommend(base)["opts"].items() if k not in ("lead", "extras")}
                track.setdefault("style", "arpegio")
        elif accomp == "apoyo":
            track = {"support": True, "style": "sostenido", "intro": False, "extras": ["strings"],
                     "ending": "largo", "melody": False}
        data = self.accomp_playback(run_dir, dict(track)) if track else self.playback_data(run_dir)
        if not data.get("ok"):
            return data, None, None
        if track:
            track.pop("save", None)
        if accomp == "nada":
            data["voices"] = [v for v in data["voices"] if v["id"] in mv.VOICE_NAMES]
        strums = mv.guitar_part(data, simple) if guitar else None   # from the written chords, before any shift
        return data, track, strums

    @staticmethod
    def _mine_finish(data: dict, parts: list[dict], k: int, accomp: str, track, strums, label: str) -> dict:
        """The other voices moved to the parts' key `k` (the parts already are), the guitar, and the parts on top.
        What accompanies moves to that key by the nearest way (up 1 rather than down 11: the same key, and the
        piano, the guitar and the choir stay where they sound well); only the parts go down octaves."""
        k = _nearest_key_shift(k)
        for v in data["voices"]:
            v["notes"] = [dict(n, midi=n["midi"] + k) for n in v["notes"]]
        if accomp == "nada":
            data["voices"] = []
        if strums is not None:
            data["voices"].append({"id": "guitar", "name": "Guitarra", "inst": "guitar",
                                   "notes": [dict(n, midi=n["midi"] + k) for n in strums]})
        data["voices"][0:0] = parts
        data["mine"] = {"label": label, "shift": k, "accomp": accomp if track or accomp == "nada" else "voces",
                        "track": track, "group": len(parts) > 1}
        return data

    def my_voice_playback(self, run_dir: str, voice: str, option: str, accomp: str = "voces",
                          guitar: bool = False, simple: bool = True, track_opts: dict | None = None) -> dict:
        """The hymn to listen to with «Mi voz» (the chosen part), all in the key of that part (a part in
        another key moves the whole hymn). `accomp`: «voces» the 4 voices under it; «pista» this hymn's
        track (as it was left, or the recommended one); «apoyo» the singer plays the guitar: only a bass
        and soft strings away from the guitar; «nada» the part alone. `guitar`: a guitar plays the chords
        of the sheet (simple or complete) too."""
        from .. import my_voice as mv

        data, track, strums = self._mine_base(run_dir, accomp, guitar, simple, track_opts)
        if not data.get("ok"):
            return data
        low, high = mv.range_of(voice)
        o = next((o for o in mv.options(data, low, high) if o["id"] == option), None)
        if o is None:
            return {"ok": False, "error": "Esa parte ya no está."}
        mine = {"id": "mine", "name": "Mi voz", "mine": True, "notes": o["notes"], "words": o["words"]}
        return self._mine_finish(data, [mine], o["shift"], accomp, track, strums, o["label"])

    @staticmethod
    def _singers(singers: list) -> list[tuple[str, tuple[int, int]]]:
        from .. import my_voice as mv
        out = []
        for i, s in enumerate(list(singers or [])[:4]):
            name = " ".join(str(s.get("name") or "").split())[:30] or f"Persona {i + 1}"
            out.append((name, mv.range_of(str(s.get("voice") or "bass"))))
        return out

    def my_group_plans(self, run_dir: str, singers: list) -> dict:
        """Several people singing together ([{name, voice}]): the best ways to share the hymn out
        (`my_voice.group_plans`)."""
        from .. import my_voice as mv

        data = self.playback_data(run_dir)
        if not data.get("ok"):
            return data
        who = self._singers(singers)
        plans = mv.group_plans(data, [r for _, r in who])
        return {"ok": True, "title": data["title"], "plans": [
            {"shift": p["shift"], "shift_label": mv._shift_label(p["shift"]) if p["shift"] else "", "fit": p["fit"],
             "parts": [{"name": who[x["singer"]][0], "label": x["label"], "fit": x["fit"], "low": x["low"],
                        "high": x["high"]} for x in p["parts"]]} for p in plans]}

    def my_group_playback(self, run_dir: str, singers: list, plan: int, accomp: str = "voces",
                          guitar: bool = False, simple: bool = True) -> dict:
        """The hymn with each singer's part of a sharing (`my_group_plans`) on top, as `my_voice_playback`."""
        from .. import my_voice as mv

        data, track, strums = self._mine_base(run_dir, accomp, guitar, simple)
        if not data.get("ok"):
            return data
        who = self._singers(singers)
        plans = mv.group_plans(data, [r for _, r in who])
        if not 0 <= int(plan) < len(plans):
            return {"ok": False, "error": "Ese reparto ya no está."}
        p = plans[int(plan)]
        parts = [{"id": f"mine{x['singer']}", "name": who[x["singer"]][0], "mine": True, "notes": x["notes"],
                  "words": x["words"]} for x in p["parts"]]
        label = ", ".join(f"{who[x['singer']][0]}: {x['label']}" for x in p["parts"])
        return self._mine_finish(data, parts, p["shift"], accomp, track, strums, label)

    def my_voice_sheet(self, run_dir: str, opts: dict) -> dict:
        """The words with the chords (opts: lang es|en, simple, capo, shift)."""
        from .. import my_voice as mv

        data = self.playback_data(run_dir)
        if not data.get("ok"):
            return data
        r = mv.chord_sheet(data, lang=opts.get("lang", "es"), simple=bool(opts.get("simple", True)),
                           shift=int(opts.get("shift", 0)), capo=bool(opts.get("capo", True)))
        return {"ok": True, "title": data["title"], **r}

    def my_voice_save_sheet(self, run_dir: str, opts: dict) -> dict:
        """Save the words with the chords as a text file in the hymn's folder."""
        r = self.my_voice_sheet(run_dir, opts)
        if not r.get("ok"):
            return r
        label = str(opts.get("label") or "").strip()   # from the player: the part it was made for
        dest = _free_name(Path(run_dir), f"{r['title']} (letra con acordes{', ' + label.lower() if label else ''})", "txt")
        dest.write_text(f"{r['title']}\n{r['text']}", encoding="utf-8")
        return {"ok": True, "path": str(dest), "folder": str(dest.parent), "name": dest.name}

    def my_voice_save_score(self, run_dir: str, voice: str, option: str, semitones: int = 0,
                            simple: bool = True, chords: str = "text") -> dict:
        """Save the singer's part (one staff, words, chord names above) as MusicXML in the hymn's folder."""
        from .. import my_voice as mv

        try:
            data = self.playback_data(run_dir)
            if not data.get("ok"):
                return data
            low, high = mv.range_of(voice)
            o = next((o for o in mv.options(data, low, high) if o["id"] == option), None)
            if o is None:
                return {"ok": False, "error": "Esa parte ya no está."}
            score = mv.part_score(data, o, int(semitones or 0), simple=bool(simple), chords=_chord_mode(chords))
            tone = f" ({mv._shift_label(int(semitones))})" if semitones else ""
            dest = _free_name(Path(run_dir), f"{data['title']} - mi voz, {o['label'].lower()}{tone}", "musicxml")
            score.write("musicxml", fp=str(dest))
            return {"ok": True, "path": str(dest), "folder": str(dest.parent), "name": dest.name}
        except Exception as e:  # noqa: BLE001
            traceback.print_exc()
            return {"ok": False, "error": f"No se pudo guardar la partitura: {e}"}

    def _group_plan(self, run_dir: str, singers: list, plan: int):
        """(data, the sharing, the singers' names) of `my_group_plans`, or (error dict, None, None)."""
        from .. import my_voice as mv

        data = self.playback_data(run_dir)
        if not data.get("ok"):
            return data, None, None
        who = self._singers(singers)
        plans = mv.group_plans(data, [r for _, r in who])
        if not 0 <= int(plan) < len(plans):
            return {"ok": False, "error": "Ese reparto ya no está."}, None, None
        return data, plans[int(plan)], [n for n, _ in who]

    def my_group_save_score(self, run_dir: str, singers: list, plan: int, semitones: int = 0,
                            simple: bool = True, chords: str = "text") -> dict:
        """Save a sharing (a staff per singer, words, chord names above) as MusicXML in the hymn's folder."""
        from .. import my_voice as mv

        try:
            data, p, names = self._group_plan(run_dir, singers, plan)
            if p is None:
                return data
            score = mv.group_score(data, p, names, int(semitones or 0), simple=bool(simple),
                                   chords=_chord_mode(chords))
            shift = p["shift"] + int(semitones or 0)
            tone = f" ({mv._shift_label(shift)})" if shift else ""
            dest = _free_name(Path(run_dir), f"{data['title']} - reparto, {', '.join(names)}{tone}", "musicxml")
            score.write("musicxml", fp=str(dest))
            return {"ok": True, "path": str(dest), "folder": str(dest.parent), "name": dest.name}
        except Exception as e:  # noqa: BLE001
            traceback.print_exc()
            return {"ok": False, "error": f"No se pudo guardar la partitura: {e}"}

    def _mine_score(self, run_dir: str, voice: str, option: str, accomp: str, semitones: int, simple: bool,
                    part: bool = True, chords: str = "symbol"):
        """The singer's part (one staff, words, chord names above) as the player has it, with the track under it
        (piano and instruments, in the part's key) when there is one; `part=False` = the track alone.
        Returns (score, data, error dict)."""
        from .. import my_voice as mv

        data, track, _ = self._mine_base(run_dir, accomp, False, simple)
        if not data.get("ok"):
            return None, data, data
        low, high = mv.range_of(voice)
        o = next((o for o in mv.options(data, low, high) if o["id"] == option), None)
        if o is None:
            return None, data, {"ok": False, "error": "Esa parte ya no está."}
        score = mv.part_score(data, o, int(semitones or 0), simple=bool(simple), chords=chords)
        if track and any(v["id"] == "piano" for v in data["voices"]):
            # with a track: my part on top, the track (piano and instruments) under it, as it sounds
            from ..accompaniment import to_score

            full = to_score(data, data["title"], _nearest_key_shift(o["shift"]) + int(semitones or 0), choir=False)
            if part:
                under = list(full.parts)
                for x in under:
                    full.remove(x)
                full.insert(0, score.parts[0])
                for x in under:
                    full.insert(0, x)
            full.metadata.composer = score.metadata.composer
            score = full
        elif not part:
            return None, data, {"ok": False, "error": "Con este acompañamiento no hay pista: elige «la pista» arriba."}
        return score, data, None

    def my_voice_score_pages(self, run_dir: str, voice: str, option: str, accomp: str = "voces",
                             semitones: int = 0, simple: bool = True) -> dict:
        """«Ver la partitura» while «Para mi voz» plays: the singer's own part (one staff, in the clef its
        notes need, words, chord names above), measure by measure as the player has them (with a track,
        its introduction and ending too, and the track under it)."""
        score, data, err = self._mine_score(run_dir, voice, option, accomp, semitones, simple)
        if err:
            return err
        return self._pages(score, f"{data['title']} - mi voz")

    def my_voice_save_track_score(self, run_dir: str, voice: str, option: str, accomp: str = "pista",
                                  semitones: int = 0, simple: bool = True, part: bool = True,
                                  chords: str = "text") -> dict:
        """Save as MusicXML what «Ver la partitura» shows with a track: my part and the track under it
        (or the track alone), in the hymn's folder."""
        from .. import my_voice as mv

        try:
            score, data, err = self._mine_score(run_dir, voice, option, accomp, semitones, simple, part,
                                                _chord_mode(chords))
            if err:
                return err
            tone = f" ({mv._shift_label(int(semitones))})" if semitones else ""
            what = "mi voz y la pista" if part else "la pista"
            dest = _free_name(Path(run_dir), f"{data['title']} - {what}{tone}", "musicxml")
            score.write("musicxml", fp=str(dest))
            return {"ok": True, "path": str(dest), "folder": str(dest.parent), "name": dest.name}
        except Exception as e:  # noqa: BLE001
            return {"ok": False, "error": f"No se pudo guardar la partitura: {e}"}

    def my_group_score_pages(self, run_dir: str, singers: list, plan: int, semitones: int = 0) -> dict:
        """A sharing's score drawn as pages to follow while it plays (as `score_pages`)."""
        from .. import my_voice as mv

        data, p, names = self._group_plan(run_dir, singers, plan)
        if p is None:
            return data
        score = mv.group_score(data, p, names, int(semitones or 0), simple=True)
        return self._pages(score, f"{data['title']} - reparto")

    def my_voice_save_midi(self, run_dir: str, mine: dict, semitones: int = 0, tempo: float = 0,
                           mix: dict | None = None) -> dict:
        """Save as MIDI what «Para mi voz» plays (one singer or a sharing, with what accompanies it and the
        guitar), a track per voice with its volume (`mix`, a voice at 0 is left out), the player's speed and
        tone, in the hymn's folder."""
        from .. import my_voice as mv
        from ..accompaniment import to_midi

        try:
            mine = dict(mine or {})
            args = (mine.get("accomp") or "voces", bool(mine.get("guitar")), mine.get("simple") is not False)
            if mine.get("group"):
                data = self.my_group_playback(run_dir, mine["group"], int(mine.get("plan") or 0), *args)
            else:
                data = self.my_voice_playback(run_dir, str(mine.get("voice") or "bass"), str(mine.get("option") or ""), *args)
            if not data.get("ok"):
                return data
            mix = {k: float(v) for k, v in (mix or {}).items()}
            if not any(v > 0 for v in mix.values()):
                mix = {v["id"]: 1.0 for v in data["voices"]}
            semitones = int(semitones or 0)
            tone = f" ({mv._shift_label(semitones)})" if semitones else ""   # the part's own key is in its label
            who = (f"reparto, {', '.join(v['name'] for v in data['voices'] if v.get('mine'))}" if data["mine"]["group"]
                   else f"mi voz, {data['mine']['label'].lower()}")
            dest = _free_name(Path(run_dir), f"{data['title']} - {who}{tone}", "mid")
            dest.write_bytes(to_midi(data, mix, tempo or data.get("tempo") or 80, semitones))
            return {"ok": True, "path": str(dest), "folder": str(dest.parent), "name": dest.name}
        except Exception as e:  # noqa: BLE001
            traceback.print_exc()
            return {"ok": False, "error": f"No se pudo guardar el MIDI: {e}"}

    def open_folder(self, folder: str) -> None:
        _open_path(Path(folder))

    def save_audio(self, run_dir: str, name: str, data_b64: str) -> dict:
        """Save the mp3 the window rendered, in the hymn's folder."""
        import base64

        dest = _free_name(Path(run_dir), name.rsplit(".", 1)[0], "mp3")
        dest.write_bytes(base64.b64decode(data_b64))
        return {"ok": True, "path": str(dest), "folder": str(dest.parent)}

    def _revalidate(self, run: Path, callback: str) -> None:
        try:
            self._rebuild_until_fresh(run)
            self._js(callback, {"run_dir": str(run), "summary": self._summary(run)})
        except Exception as e:  # noqa: BLE001
            traceback.print_exc()
            self._js("onError", {"message": str(e) or e.__class__.__name__})
        finally:
            self._busy = False

    # ------------------------------------------------------------------ new version
    def check_update(self) -> dict:
        from .updates import check

        return check()

    def open_download(self, url: str) -> None:
        """Open a release download in the browser (only links of Coralis on GitHub)."""
        import webbrowser

        from .updates import REPO

        if url.startswith(f"https://github.com/{REPO}/"):
            webbrowser.open(url)

    def open_work_dir(self) -> None:
        _open_path(work_dir())

    def history(self) -> list[dict]:
        items = []
        for d in work_dir().iterdir():
            marker = d / "final.txt"
            if not d.is_dir() or not marker.exists():
                continue
            items.append(self._summary(d))
        items.sort(key=lambda x: x["time"], reverse=True)
        return items   # all of them: the window filters (favourites, needing attention) and searches

    # ------------------------------------------------------------------ the hymn's files (tab «Archivos»)
    def files_of(self, run_dir: str) -> list[dict]:
        """What the user can open in the hymn's folder: the scores Coralis made and everything saved from it
        (audio, video, PDF, MIDI, chord sheets), newest first. Coralis' own working files are left out."""
        run = Path(run_dir)
        if not run.is_dir():
            return []
        out = []
        for f in run.iterdir():
            kind = _FILE_KINDS.get(f.suffix.lower())
            if not f.is_file() or kind is None or f.name in _INTERNAL_FILES or f.name.startswith("."):
                continue
            st = f.stat()
            out.append({"name": f.name, "kind": kind, "size": st.st_size, "mtime": st.st_mtime,
                        "when": datetime.fromtimestamp(st.st_mtime).strftime("%d/%m/%Y %H:%M")})
        out.sort(key=lambda x: -x["mtime"])
        return out

    def open_file(self, run_dir: str, name: str) -> bool:
        """Open one file of the hymn's folder (a score in MuseScore if it is installed)."""
        from ..tools import find_musescore

        run = Path(run_dir).resolve()
        path = (run / name).resolve()
        if path.parent != run or not path.is_file():   # only files right inside the hymn's folder
            return False
        ms = find_musescore(self._cfg) if path.suffix.lower() in (".musicxml", ".mxl", ".mid") else None
        if ms and path.suffix.lower() != ".mid":
            subprocess.Popen([str(ms), str(path)])
        else:
            _open_path(path)
        return True

    def set_favorite(self, run_dir: str, on: bool) -> bool:
        """★: a hymn the user loves. Kept inside the hymn's folder (it travels with it)."""
        mark = Path(run_dir) / FAVORITE
        try:
            if on:
                mark.write_text("★\n", encoding="utf-8")
            else:
                mark.unlink(missing_ok=True)
        except OSError:
            return False
        return True

    def marks_get(self, run_dir: str) -> list:
        """«Compases difíciles» of a hymn ([{from, to, note}]), from its folder; [] if none or unreadable."""
        data = _read_json(Path(run_dir) / MARKS_FILE, {})
        marks = data.get("marks") if isinstance(data, dict) else None
        return [m for m in (marks or []) if isinstance(m, dict) and "from" in m]

    def marks_save(self, run_dir: str, marks: list) -> bool:
        clean = [{"from": str(m.get("from")), "to": str(m.get("to") or m.get("from")),
                  "note": str(m.get("note") or "")[:200]} for m in marks or [] if isinstance(m, dict)]
        return _write_json_atomic(Path(run_dir) / MARKS_FILE, {"version": 1, "marks": clean})

    # ------------------------------------------------------------------ «Ensayos»: repertoires of hymns
    def rehearsals(self) -> list:
        """The repertoires (Documentos/Coralis/ensayos.json), each hymn checked: is it still in the library?"""
        data = _read_json(work_dir() / REHEARSALS, {})
        items = data.get("items") if isinstance(data, dict) else None
        out = []
        for r in items or []:
            if not isinstance(r, dict):
                continue
            hymns = []
            for h in r.get("hymns") or []:
                run = work_dir() / str(h.get("folder", ""))
                here = bool(h.get("folder")) and (run / "final.txt").exists()
                title = h.get("title") or h.get("folder", "")
                if here:
                    try:
                        title = self._summary(run)["title"]
                    except Exception:  # noqa: BLE001  a damaged folder still shows by its saved name
                        pass
                hymns.append({**h, "title": title, "run_dir": str(run) if here else None, "present": here})
            out.append({**r, "hymns": hymns})
        return out

    def rehearsals_save(self, items: list) -> bool:
        clean = []
        for r in items or []:
            if not isinstance(r, dict) or not str(r.get("name", "")).strip():
                continue
            hymns = [{"folder": str(h.get("folder")), "title": str(h.get("title") or "")[:200],
                      "status": h.get("status") if h.get("status") in ("pendiente", "practicando", "listo") else "pendiente",
                      "notes": str(h.get("notes") or "")[:2000], "version": str(h.get("version") or "")[:60]}
                     for h in r.get("hymns") or [] if isinstance(h, dict) and h.get("folder")]
            clean.append({"id": str(r.get("id") or ""), "name": " ".join(str(r["name"]).split())[:80],
                          "date": str(r.get("date") or "")[:10], "notes": str(r.get("notes") or "")[:4000], "hymns": hymns})
        return _write_json_atomic(work_dir() / REHEARSALS, {"version": 1, "items": clean})

    def rehearsal_collect(self, name: str, entries: list) -> dict:
        """«Exportar el ensayo»: a copy of what was saved for each hymn, in Documentos/Coralis/Ensayos/<name>/
        «NN Título»/ (the originals stay in each hymn's folder)."""
        base = work_dir() / "Ensayos" / (_safe_name(name) or "Ensayo")
        copied = 0
        for i, (run_dir, names) in enumerate(entries or [], 1):
            run = Path(run_dir)
            try:
                title = self._summary(run)["title"]
            except Exception:  # noqa: BLE001
                title = run.name
            dest = base / f"{i:02d} {_safe_name(title) or run.name}"
            allowed = {f["name"] for f in self.files_of(str(run))}   # only what the user saved, never Coralis' own files
            for n in names or []:
                src = run / Path(str(n)).name
                if src.name in allowed and src.is_file():
                    dest.mkdir(parents=True, exist_ok=True)
                    shutil.copy2(src, _free_name(dest, src.stem, src.suffix.lstrip(".")))
                    copied += 1
        return {"ok": copied > 0, "folder": str(base), "copied": copied,
                **({} if copied else {"error": "No había archivos para copiar."})}

    def set_hymn_reviewed(self, run_dir: str, on: bool) -> dict:
        """«✓ Himno revisado»: out of «Necesitan atención» without going measure by measure. Only a mark (the notes
        do not change). It keeps the doubtful measures of that moment: one that becomes doubtful later (after a
        rebuild or a correction) counts again."""
        run = Path(run_dir)
        try:
            if on:
                info = _read_json(run / "validation.json", {})
                _write_json_atomic(run / HYMN_REVIEWED, {"version": 1, "at": datetime.now().isoformat(timespec="seconds"),
                                                         "doubtful": [str(x) for x in info.get("doubtful_measures", [])]})
            else:
                (run / HYMN_REVIEWED).unlink(missing_ok=True)
        except OSError:
            return {"ok": False}
        return {"ok": True, **self._review_state(run, _read_json(run / "validation.json", {}).get("doubtful_measures", []))}

    def _review_state(self, run: Path, doubtful: list) -> dict:
        """How many doubtful measures the user has not looked at yet: minus the ones marked «revisado» in «Revisar»
        (by index, so the labels come from notas.json) and the ones the whole-hymn mark covers."""
        labels = [str(x) for x in doubtful]
        whole = _read_json(run / HYMN_REVIEWED, None)
        seen = set((whole or {}).get("doubtful") or [])
        marks = {}
        if (run / "correcciones.json").exists():
            marks = (_read_json(run / "correcciones.json", {}) or {}).get("reviewed") or {}
        if marks and labels:
            for m in _read_json(run / "notas.json", []):
                if marks.get(str(m.get("index"))):
                    seen.add(str(m.get("label")))
        todo = [x for x in labels if x not in seen]
        return {"todo": len(todo), "hymn_reviewed": whole is not None,
                "reviewed_all": bool(labels) and not todo}

    def has_musescore(self) -> bool:
        from ..tools import find_musescore

        return find_musescore(self._cfg) is not None

    # ------------------------------------------------------------------ work
    def _summary(self, run: Path) -> dict:
        title = (run / "final.txt").read_text(encoding="utf-8").strip().rsplit(".", 1)[0]
        info = {}
        try:
            info = json.loads((run / "validation.json").read_text(encoding="utf-8"))
        except (OSError, ValueError):
            pass
        t = datetime.fromtimestamp((run / "final.txt").stat().st_mtime)
        own = None
        if (run / OWN).exists():
            try:
                own = json.loads((run / OWN).read_text(encoding="utf-8"))
            except (OSError, ValueError):
                own = {}
        return {
            "run_dir": str(run),
            "title": title,
            "own": own is not None,
            "time": t.isoformat(),
            "when": t.strftime("%d/%m/%Y %H:%M"),
            "measures": info.get("measures") or (own or {}).get("measures"),
            "verses": info.get("verses"),
            "doubtful": info.get("doubtful_measures", []),
            "has_digital": (run / f"{title} (copia digital).musicxml").exists(),
            "has_versions": _has_versions(run),
            "pending": (run / PENDING).exists(),
            "favorite": (run / FAVORITE).exists(),
            "generated": _generated(run),
            **self._review_state(run, info.get("doubtful_measures", [])),
        }

    def _run(self, paths: list[Path], lyrics: str | None, title: str | None) -> None:
        from ..pipeline import recognize, validate_run

        staging = None
        try:
            name = title or paths[0].stem
            if len(paths) == 1:
                src = paths[0]
            else:  # several pages: copy them, in the order given, into one folder
                staging = Path(tempfile.mkdtemp(prefix="coralis-"))
                src = staging / name
                src.mkdir()
                for i, p in enumerate(paths, start=1):
                    shutil.copyfile(p, src / f"{i:03d}{p.suffix.lower()}")
            if not lyrics:
                auto = paths[0].with_suffix(".txt")
                lyrics = str(auto) if auto.is_file() else None

            def progress(msg: str, frac: float | None) -> None:
                self._js("onProgress", {"message": _friendly(msg), "fraction": frac})

            run_dir = recognize(src, self._cfg, work_dir(), lyrics, title=title, progress=progress)
            self._js("onProgress", {"message": "Votando entre las lecturas y revisando las reglas…", "fraction": 0.92})
            validate_run(run_dir, self._cfg)
            self._js("onDone", self._summary(run_dir))
        except Exception as e:  # noqa: BLE001  (show any failure to the user instead of dying silently)
            traceback.print_exc()
            self._js("onError", {"message": str(e) or e.__class__.__name__})
        finally:
            self._busy = False
            if staging:
                shutil.rmtree(staging, ignore_errors=True)


def _unfill(data: dict) -> None:
    """correcciones.json without the voices Coralis made: what those voices had before comes back."""
    fill = data.pop("fill", None) or {}
    voices = (fill.get("voices") or []) + (fill.get("lowered") or [])   # the tune lowered for men: back too
    before = fill.get("before") or {}
    for name in ("rhythm", "edits"):
        table = data.setdefault(name, {})
        for idx in list(table):
            for v in voices:
                table[idx].pop(v, None)
            if not table[idx]:
                table.pop(idx)
        for idx, per in (before.get(name) or {}).items():
            table.setdefault(idx, {}).update(per)


def _slots(run: Path) -> tuple | None:
    """The voices of a duet or trio made with «Completar las voces» (its file has one part per voice)."""
    from ..pipeline import _ensemble

    plan = _ensemble(run)
    return tuple(plan["slots"]) if plan else None


def _generated(run: Path) -> list[str]:
    """The voices of this hymn that Coralis made («Completar las voces»)."""
    p = run / "correcciones.json"
    if not p.exists():
        return []
    try:
        return (json.loads(p.read_text(encoding="utf-8")).get("fill") or {}).get("voices") or []
    except (OSError, ValueError):
        return []


def final_file_of(run: Path) -> Path | None:
    from ..pipeline import final_file

    return final_file(run)


def _own_source(run: Path) -> str | None:
    try:
        return json.loads((run / OWN).read_text(encoding="utf-8")).get("source")
    except (OSError, ValueError):
        return None


def _has_versions(run: Path) -> bool:
    try:
        return bool(json.loads((run / "versiones.json").read_text(encoding="utf-8")))
    except (OSError, ValueError):
        return False


def _chord_mode(mode) -> str:
    """How the chord names go in a saved score: «text» (never sound), «symbol» (MuseScore plays them), «none»."""
    return mode if mode in ("text", "symbol", "none") else "text"


def _free_name(folder: Path, name: str, ext: str) -> Path:
    """A file name in this folder that does not write over another one."""
    safe = re.sub(r'[\\/:*?"<>|]+', " ", name).strip() or "archivo"
    dest = folder / f"{safe}.{ext}"
    n = 2
    while dest.exists():
        dest = folder / f"{safe} ({n}).{ext}"
        n += 1
    return dest


def _note_heads(svg: str) -> list[list[float]]:
    """Centre of each note head of a Verovio drawing, in the units of its outer viewBox, in order."""
    outer = re.search(r'<svg[^>]*viewBox="0 0 ([\d.]+) ([\d.]+)"', svg)
    inner = re.search(r'class="definition-scale"[^>]*viewBox="0 0 ([\d.]+) ([\d.]+)"', svg)
    margin = re.search(r'class="page-margin" transform="translate\(([\d.-]+), ([\d.-]+)\)"', svg)
    if not (outer and inner):
        return []
    k = float(outer.group(1)) / float(inner.group(1))
    mx, my = (float(margin.group(1)), float(margin.group(2))) if margin else (0.0, 0.0)
    heads = []
    for note in re.finditer(r'class="note"[\s\S]*?class="notehead"[\s\S]*?translate\(([\d.-]+), ([\d.-]+)\)', svg):
        heads.append([(float(note.group(1)) + mx + 150) * k, (float(note.group(2)) + my) * k])  # +150: half a head
    return heads


def _thumb(path: Path, width: int = 320) -> str | None:
    """Small PNG of a measure crop as a data URI (the window cannot read arbitrary files)."""
    import base64
    import io

    from PIL import Image

    if not path.exists():
        return None
    img = Image.open(path).convert("L")
    if img.width > width:
        img = img.resize((width, max(1, round(img.height * width / img.width))))
    buf = io.BytesIO()
    img.save(buf, format="PNG", optimize=True)
    return "data:image/png;base64," + base64.b64encode(buf.getvalue()).decode("ascii")


def _friendly(msg: str) -> str:
    """Pipeline log line -> short sentence for the window."""
    if msg.startswith("Carpeta de trabajo"):
        return "Preparando las páginas…"
    if "página(s)" in msg:
        return "Mejorando la imagen…"
    if msg.startswith("Variantes de imagen"):
        return "Mejorando la imagen…"
    if msg.startswith("Preparando"):
        return "Preparando los lectores de partituras (la primera vez se descargan, puede tardar varios minutos)…"
    if msg.startswith("Leyendo"):
        return "Leyendo la partitura…"
    if msg.startswith("[") and "/" in msg:
        done = msg[1:msg.index("]")]
        return f"Leyendo la partitura… ({done.replace('/', ' de ')})"
    if msg.startswith("Letra tomada"):
        return "Usando la letra del archivo de texto…"
    return msg


def _selftest(score: str) -> int:
    """`Coralis --selftest <score>`: install what is missing and convert one score without
    the window (checks a freshly built app, here or on GitHub's machines)."""
    from .. import tools
    from ..pipeline import recognize, validate_run

    cfg = load_config(None)
    tools.set_progress(lambda msg, frac: print(f"  [instalación] {msg}", flush=True))
    tools.install_missing(cfg)
    out = Path(tempfile.mkdtemp(prefix="coralis-selftest-"))
    run_dir = recognize(Path(score), cfg, out, None, progress=lambda m, f: print(" ", m, flush=True))
    validate_run(run_dir, cfg)
    from ..ocr import lyrics_ocr, system_ocr

    rows = lyrics_ocr.rows_for(run_dir) if system_ocr.available() else None
    print(f"Lector de letra propio: {'sí' if system_ocr.available() else 'NO'}, "
          f"{sum(len(r) for r in rows or [])} renglones leídos", flush=True)
    final = (run_dir / "final.txt").read_text(encoding="utf-8").strip()
    print(f"OK: {run_dir / final}")
    return 0


def _check() -> int:
    """`Coralis --check`: the libraries load and a measure can be drawn (a quick test of a
    freshly built app; nothing is downloaded)."""
    from music21 import corpus  # noqa: F401  (imported by the pipeline)

    from .. import pipeline  # noqa: F401  (numpy, OpenCV, music21, pypdfium2...)
    from ..config import load_config as _load
    from ..output.render import render_voice_svg  # noqa: F401
    import verovio

    tk = verovio.toolkit(False)
    tk.setResourcePath(str(Path(verovio.__file__).parent / "data"))
    _load(None)
    print("OK: Coralis", verovio.__name__, "listo")
    return 0


def main() -> int:
    # a windowed app opens a black console for every console program it runs (pip, homr,
    # Audiveris), which the user could close mid-install: hide them in every mode
    _hide_child_consoles()
    if len(sys.argv) >= 2 and sys.argv[1] == "--check":
        return _check()
    if len(sys.argv) >= 3 and sys.argv[1] == "--selftest":
        return _selftest(sys.argv[2])
    log = work_dir() / f"{APP_NAME}.log"
    if sys.stdout is None or sys.stderr is None:  # windowed app: no console to print to
        fh = open(log, "a", encoding="utf-8", buffering=1)  # noqa: SIM115
        sys.stdout = sys.stdout or fh
        sys.stderr = sys.stderr or fh
    if os.name == "nt":  # the taskbar shows Coralis' icon, not Python's
        import ctypes

        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("Coralis.App")
    # Verovio loaded once here, before the window's threads use it («Aprende» asks for several examples at
    # once). In the 0.15.1 app its DLL was missing (see coralis.spec) and a half-loaded Verovio gave
    # «module 'verovio' has no attribute 'enableLog'». numpy first: it carries the same C++ runtime.
    try:
        import numpy  # noqa: F401
        import verovio  # noqa: F401
    except Exception:  # noqa: BLE001  (the window opens anyway; drawing says what failed)
        traceback.print_exc()

    api = Api()
    window = webview.create_window(
        "Coralis · Partituras corales a MusicXML", str(HERE / "index.html"), js_api=api,
        width=880, height=760, min_size=(560, 600),
    )
    api._window = window

    def on_closing():   # closing Coralis while recording: the video is finished and kept, not left broken
        rec = getattr(api, "_rec", None)
        if rec is not None and rec.recording:
            try:
                api.screen_record_stop()
            except Exception:  # noqa: BLE001
                traceback.print_exc()

    window.events.closing += on_closing

    def on_drop(e):
        files = e.get("dataTransfer", {}).get("files", [])
        paths = [f.get("pywebviewFullPath") for f in files if f.get("pywebviewFullPath")]
        api._js("addFiles", api._describe(paths))

    def bind(win):
        win.dom.document.events.drop += DOMEventHandler(on_drop, True, True)

    _mac_app_name()
    _forget_old_pages()
    # private_mode (pywebview's default) forgets what the window remembers (localStorage) on closing
    webview.start(bind, window, icon=str(HERE / "coralis.ico"), localization=MENUS_ES,
                  private_mode=False, storage_path=str(_web_storage()), http_port=_free_port())
    return 0


# the Mac menu bar in Spanish (pywebview's are in English); «Edición» must stay: ⌘C ⌘V ⌘A live there
MENUS_ES = {
    "global.quitConfirmation": "¿Seguro que quieres salir?", "global.ok": "Aceptar", "global.quit": "Salir",
    "global.cancel": "Cancelar", "global.saveFile": "Guardar archivo",
    "cocoa.menu.about": "Acerca de", "cocoa.menu.services": "Servicios", "cocoa.menu.view": "Visualización",
    "cocoa.menu.edit": "Edición", "cocoa.menu.hide": "Ocultar", "cocoa.menu.hideOthers": "Ocultar otros",
    "cocoa.menu.showAll": "Mostrar todo", "cocoa.menu.quit": "Salir de", "cocoa.menu.fullscreen": "Pantalla completa",
    "cocoa.menu.cut": "Cortar", "cocoa.menu.copy": "Copiar", "cocoa.menu.paste": "Pegar",
    "cocoa.menu.selectAll": "Seleccionar todo",
}


def _mac_app_name() -> None:
    """Run from the code (not the .app), macOS calls the app «Python» in the menu bar: name it Coralis.
    It has to be set before the window library starts the app."""
    if sys.platform != "darwin":
        return
    try:
        from Foundation import NSBundle

        bundle = NSBundle.mainBundle()
        for info in (bundle.localizedInfoDictionary(), bundle.infoDictionary()):
            if info is not None:
                info["CFBundleName"] = APP_NAME
        import AppKit

        AppKit.NSWindow.setAllowsAutomaticWindowTabbing_(False)   # one window: no «Mostrar barra de pestañas»
    except Exception:  # noqa: BLE001  (only the name in the menu bar)
        traceback.print_exc()


if __name__ == "__main__":
    sys.exit(main())
