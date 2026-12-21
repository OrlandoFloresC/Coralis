"""Concatenate per-page recognition results into a single score."""

from __future__ import annotations

import copy
import shutil
from pathlib import Path

from music21 import note, stream


def load_score(path: Path) -> stream.Score:
    from .score import _parse   # the engines' small faults tidied (ending numbers, divisions 0)

    s = _parse(Path(path))
    if isinstance(s, stream.Opus):  # some exports wrap movements in an Opus
        s = s.scores[0] if len(s.scores) == 1 else _concat(list(s.scores))[0]
    return s


def _concat(scores: list[stream.Score]) -> tuple[stream.Score, list[str]]:
    warnings: list[str] = []
    base = copy.deepcopy(scores[0])
    base_parts = list(base.parts)
    next_number = {i: _last_number(p) + 1 for i, p in enumerate(base_parts)}
    for k, sc in enumerate(scores[1:], start=2):
        parts = list(sc.parts)
        if len(parts) != len(base_parts):
            warnings.append(
                f"Fragmento {k}: {len(parts)} partes frente a {len(base_parts)} en el primero; "
                "se unen por orden y las sobrantes se descartan."
            )
        for i, part in enumerate(parts[: len(base_parts)]):
            for m in part.getElementsByClass(stream.Measure):
                m2 = copy.deepcopy(m)
                m2.number = next_number[i]
                next_number[i] += 1
                base_parts[i].append(m2)
        # the parts this fragment lacks rest through it (Audiveris made a movement of only one staff for
        # the bars of rest of «Gloria in excelsis deo»: the other voices were left with nothing there)
        lead = list(parts[0].getElementsByClass(stream.Measure)) if parts else []
        for i in range(len(parts), len(base_parts)):
            for m in lead:
                length = m.highestTime or m.barDuration.quarterLength
                m2 = stream.Measure(number=next_number[i])
                r = note.Rest(quarterLength=length)
                r.fullMeasure = True
                m2.append(r)
                next_number[i] += 1
                base_parts[i].append(m2)
    return base, warnings


def _last_number(part: stream.Part) -> int:
    ms = list(part.getElementsByClass(stream.Measure))
    return ms[-1].number if ms else 0


def merge_pages(files: list[Path], out: Path) -> tuple[Path, list[str]]:
    """Join several MusicXML files. A single file is copied untouched (keeps the engine's layout)."""
    if not files:
        raise ValueError("No hay MusicXML para unir.")
    if len(files) == 1:
        dest = out.with_suffix(files[0].suffix)
        shutil.copyfile(files[0], dest)
        return dest, []
    out = out.with_suffix(".musicxml")
    scores = [load_score(f) for f in files]
    merged, warnings = _concat(scores)
    out.parent.mkdir(parents=True, exist_ok=True)
    try:
        _write_with_notation(merged, out)
    except Exception as e:  # noqa: BLE001  (KeyError, StreamException «already found in this Stream»…, timeout)
        # music21 re-makes the notation on writing and breaks on some engine output (a note of
        # voice 7 running past the bar into a measure without voice 7: KeyError '7'), or never ends
        # (makeRests going round for half an hour on a homr reading of «Ven ¡oh Todopoderoso!»,
        # Himnario Metodista 22). The pages are already notated: write them as they are.
        merged.write("musicxml", fp=str(out), makeNotation=False)
        warnings.append(f"Las páginas se unieron sin rehacer la notación ({type(e).__name__}).")
    return out, warnings


WRITE_TIMEOUT = 90  # seconds; a normal write takes one or two


def _write_with_notation(score: stream.Score, out: Path) -> None:
    """The usual write (music21 re-makes the notation), on a copy in a thread that is given up after
    WRITE_TIMEOUT seconds: the thread cannot be stopped, but it only writes to a temporary file and ends
    with the process."""
    import threading

    tmp = out.with_name(out.stem + ".tmp" + out.suffix)
    copy_ = copy.deepcopy(score)
    result: dict = {}

    def run():
        try:
            copy_.write("musicxml", fp=str(tmp))
            result["ok"] = True
        except Exception as e:  # noqa: BLE001
            result["error"] = e

    t = threading.Thread(target=run, daemon=True)
    t.start()
    t.join(WRITE_TIMEOUT)
    if t.is_alive():
        raise TimeoutError(f"music21 no terminó de escribir en {WRITE_TIMEOUT} s")
    if "error" in result:
        raise result["error"]
    tmp.replace(out)
