"""Text lines of a page image, read by the operating system's own text recognizer.

macOS: Vision (VNRecognizeTextRequest). Windows: Windows.Media.Ocr (winrt). Elsewhere, or if the
recognizer is missing, no lines: Coralis then keeps what Audiveris read.

Each line: {"text", "x0", "y0", "x1", "y1"} in pixels of the image, y growing downwards.
"""

from __future__ import annotations

import io
import sys
from pathlib import Path


def available() -> bool:
    if sys.platform == "darwin":
        try:
            import Vision  # noqa: F401
            return True
        except ImportError:
            return False
    if sys.platform == "win32":
        try:
            return _windows_engine(("es-ES", "en-US")) is not None
        except Exception:  # noqa: BLE001
            return False
    return False


def read_lines(image, languages: tuple[str, ...] = ("es-ES", "en-US")) -> list[dict]:
    """`image`: a path or a PIL image (a cropped band reads much better than a whole page)."""
    try:
        if sys.platform == "darwin":
            return _with_timeout(_vision_lines, image, languages)
        if sys.platform == "win32":
            return _windows_lines(image, languages)
    except Exception:  # noqa: BLE001  (no recognizer: keep Audiveris' lyrics)
        return []
    return []


_STUCK = []   # times Vision stopped answering in this process; after _MAX_STUCK not asked again
_MAX_STUCK = 3


def _with_timeout(fn, *args, seconds: float = 60):
    """fn(*args) in a thread, given up after `seconds`: Vision has hung once for good inside
    VNRecognizeTextRequest (a batch stood still 18 min on a band that reads in 0.1 s alone).
    The stuck thread is left behind (daemon); the lyrics then stay Audiveris'."""
    import threading

    if len(_STUCK) >= _MAX_STUCK:
        return []
    out: list = []
    th = threading.Thread(target=lambda: out.append(fn(*args)), daemon=True)
    th.start()
    th.join(seconds)
    if th.is_alive():
        # one band given up, not the whole process: a regression run lost the lyrics of 9 hymns
        # of 10 after a single slow band. Only a Vision that keeps hanging is left alone.
        _STUCK.append(True)
        print(f"[ocr] Vision no respondió en {seconds:.0f} s ({len(_STUCK)}/{_MAX_STUCK})", file=sys.stderr)
        return []
    return out[0] if out else []


_WIN_ENGINES: dict = {}


def _windows_engine(languages):
    """Windows.Media.Ocr for the first wanted language installed (any Spanish will do for es-ES:
    a Spanish Windows often has only es-MX), else the user's own languages; None if there is none."""
    key = tuple(languages)
    if key in _WIN_ENGINES:
        return _WIN_ENGINES[key]
    from winrt.windows.globalization import Language
    from winrt.windows.media.ocr import OcrEngine

    installed = [lang.language_tag for lang in OcrEngine.available_recognizer_languages]
    engine = None
    for want in languages:
        base = want.split("-")[0].lower()
        tag = next((t for t in installed if t.lower() == want.lower()), None) \
            or next((t for t in installed if t.split("-")[0].lower() == base), None)
        if tag:
            engine = OcrEngine.try_create_from_language(Language(tag))
            if engine is not None:
                break
    if engine is None:
        engine = OcrEngine.try_create_from_user_profile_languages()
    _WIN_ENGINES[key] = engine
    return engine


def _run_async(op):
    """Wait for a WinRT async operation, also from a thread that already runs an event loop."""
    import asyncio
    import threading

    async def wait():
        return await op

    try:
        asyncio.get_running_loop()
    except RuntimeError:
        return asyncio.run(wait())
    box: dict = {}

    def worker():
        try:
            box["value"] = asyncio.run(wait())
        except BaseException as exc:  # noqa: BLE001
            box["error"] = exc

    t = threading.Thread(target=worker)
    t.start()
    t.join()
    if "error" in box:
        raise box["error"]
    return box["value"]


def _windows_lines(image, languages) -> list[dict]:
    import re

    import numpy as np
    from PIL import Image

    engine = _windows_engine(languages)
    if engine is None:
        return []
    img = (image if isinstance(image, Image.Image) else Image.open(image)).convert("L")
    pixels = np.asarray(img)
    out = []
    for row in _word_rows(_windows_words(engine, img, 0, 0)):
        # each line read again on its own: Windows skips short words («en», «3. Je») among the
        # other lines. The second reading leads; a word only the first one saw, where the second
        # has nothing, is kept («en él.»)
        hgt = max(w["y1"] - w["y0"] for w in row)
        top = max(0, int(min(w["y0"] for w in row) - 0.35 * hgt))
        bot = min(img.height, int(max(w["y1"] for w in row) + 0.35 * hgt))
        again = [w for w in _windows_words(engine, img.crop((0, top, img.width, bot)), 0, top)
                 if top <= (w["y0"] + w["y1"]) / 2 <= bot]
        again_rows = _word_rows(again)
        if len(again_rows) == 1:
            new = again_rows[0]
            row = sorted(new + [w for w in row if not any(
                min(w["x1"], n["x1"]) - max(w["x0"], n["x0"]) > 0 for n in new)], key=lambda w: w["x0"])
        row = _fill_gaps(engine, img, pixels, row, top, bot)
        text = row[0]["text"]
        for a, b in zip(row, row[1:]):
            text += (" - " if _hyphen_between(pixels, a, b, row) else " ") + b["text"]
        text = re.sub(r"^(\d{1,2})\s*[•·]\s*", r"\1. ", text)   # «3•Je» → «3. Je»
        out.append({"text": text, "x0": min(w["x0"] for w in row), "y0": min(w["y0"] for w in row),
                    "x1": max(w["x1"] for w in row), "y1": max(w["y1"] for w in row)})
    return out


def _fill_gaps(engine, img, pixels, row: list[dict], top: int, bot: int) -> list[dict]:
    """A word Windows skipped even on the line alone (touched by a slur: «en él.») leaves ink in a
    gap of the line. Alone it is not recognized either; read with the words on each side it is."""
    heights = sorted(w["y1"] - w["y0"] for w in row)
    h = heights[len(heights) // 2]
    base = sorted(w["y1"] for w in row)[len(row) // 2]
    y0, y1 = max(0, int(base - 0.85 * h)), min(pixels.shape[0], int(base - 0.1 * h))
    added: list[dict] = []
    ends = row + [{"text": "", "x0": img.width, "x1": img.width, "y0": 0, "y1": 0}]
    for a, b in zip(ends, ends[1:]):
        gx0, gx1 = int(a["x1"]) + 3, int(b["x0"]) - 3
        if gx1 - gx0 < 0.6 * h or y1 - y0 < 3:
            continue
        ink = int((pixels[y0:y1, gx0:gx1] < 128).any(axis=0).sum())
        if ink < 0.5 * h or (b["text"] and _hyphen_between(pixels, a, b, row) and ink < 1.7 * h):
            continue
        box = (max(0, int(a["x0"] - 0.3 * h)), top, min(img.width, int(b["x1"] + 0.3 * h)), bot)
        for zoom in (2.0, 1.0):
            found = [w for w in _windows_words(engine, img.crop(box), box[0], top, zoom=zoom)
                     if gx0 - 2 <= w["x0"] and w["x1"] <= gx1 + 2 and w["text"].strip("-–—_")]
            if found:
                added += found
                break
    return sorted(row + added, key=lambda w: w["x0"]) if added else row


def _windows_words(engine, img, dx: float, dy: float, zoom: float = 2.0, pad: int = 30) -> list[dict]:
    """The words Windows reads in `img`, enlarged by `zoom` on a white margin (small lyrics type
    reads much better), with their boxes in the coordinates of the image `img` was cut from."""
    from PIL import Image, ImageOps
    from winrt.windows.graphics.imaging import BitmapPixelFormat, SoftwareBitmap
    from winrt.windows.media.ocr import OcrEngine
    from winrt.windows.storage.streams import DataWriter

    limit = int(OcrEngine.max_image_dimension or 0)
    if limit:
        zoom = min(zoom, (limit - 2 * pad) / max(img.size))
    big = img.resize((max(1, int(img.width * zoom)), max(1, int(img.height * zoom))), Image.LANCZOS)
    big = ImageOps.expand(big, pad, fill=255)
    writer = DataWriter()
    writer.write_bytes(big.tobytes())
    bitmap = SoftwareBitmap.create_copy_from_buffer(writer.detach_buffer(), BitmapPixelFormat.GRAY8,
                                                    big.width, big.height)
    result = _run_async(engine.recognize_async(bitmap))
    words = []
    for line in result.lines:
        for wd in line.words:
            r = wd.bounding_rect
            if wd.text.strip():
                words.append({"text": wd.text.strip(),
                              "x0": dx + (r.x - pad) / zoom, "y0": dy + (r.y - pad) / zoom,
                              "x1": dx + (r.x + r.width - pad) / zoom, "y1": dy + (r.y + r.height - pad) / zoom})
    return words


def _word_rows(words: list[dict]) -> list[list[dict]]:
    """Windows gives the widely spaced syllables of a lyrics line as separate «lines», mixing the
    stanzas: the words are put back into printed lines by height (a word belongs to a line when most
    of its height lies within the line's), each left to right."""
    rows: list[list[dict]] = []
    for w in sorted(words, key=lambda w: (w["y0"] + w["y1"]) / 2):
        h = max(1.0, w["y1"] - w["y0"])
        best, best_ov = None, 0.0
        for row in rows:
            top = sorted(x["y0"] for x in row)[len(row) // 2]
            bot = sorted(x["y1"] for x in row)[len(row) // 2]
            ov = (min(bot, w["y1"]) - max(top, w["y0"])) / min(h, max(1.0, bot - top))
            if ov > best_ov:
                best, best_ov = row, ov
        if best is not None and best_ov >= 0.5:
            best.append(w)
        else:
            rows.append([w])
    return [sorted(r, key=lambda w: w["x0"]) for r in sorted(rows, key=lambda r: min(w["y0"] for w in r))]


def _hyphen_between(pixels, a: dict, b: dict, row: list[dict]) -> bool:
    """Windows drops the hyphens between the syllables of a word (Vision keeps them): look for one
    in the gap between two words — a short, thin, dark stroke at the middle of the lowercase
    letters, standing alone (not an extender line at the foot of the letters)."""
    if a["text"].endswith("-") or b["text"].startswith("-"):
        return False   # already there
    heights = sorted(w["y1"] - w["y0"] for w in row)
    h = heights[len(heights) // 2]
    base = sorted(w["y1"] for w in row)[len(row) // 2]          # foot of the letters
    x0, x1 = int(a["x1"]) + 2, int(b["x0"]) - 2
    if x1 - x0 < 3:
        return False
    y0, y1 = int(base - 0.85 * h), int(base - 0.1 * h)          # the lowercase body, above the foot
    if y0 < 0 or y1 > pixels.shape[0] or y1 - y0 < 3:
        return False
    import numpy as np

    dark = pixels[y0:y1, x0:x1] < 128
    cols = np.flatnonzero(dark.any(axis=0))
    if len(cols) == 0:
        return False
    # the widest run of neighbouring dark columns
    runs, start = [], cols[0]
    for c0, c1 in zip(cols, cols[1:]):
        if c1 - c0 > 2:
            runs.append((start, c0))
            start = c1
    runs.append((start, cols[-1]))
    for r0, r1 in runs:
        width = r1 - r0 + 1
        if not (0.2 * h <= width <= 1.6 * h):
            continue
        ys = np.flatnonzero(dark[:, r0:r1 + 1].any(axis=1))
        thick = ys[-1] - ys[0] + 1
        mid = y0 + (ys[0] + ys[-1]) / 2
        if thick <= 0.3 * h and base - 0.75 * h <= mid <= base - 0.2 * h:
            return True
    return False


def _vision_lines(image, languages) -> list[dict]:
    """Vision reads the band as it is; when a read with a white margin around it, or at half size,
    finds clearly more words, that read is taken instead. Lyrics with wide gaps between short
    syllables («mor  ta  les  to  dos», the Himnario Adventista) lose two thirds of their words in
    the plain read and almost none with the margin. Merging the reads was tried and dropped: the
    boxes differ between reads, so pieces came twice and elision marks «_» got lost (Mi Dios 85→53)."""
    from PIL import Image, ImageOps

    img = (image if isinstance(image, Image.Image) else Image.open(image)).convert("L")
    best = _vision_once(img, languages)
    words = lambda frags: sum(len(f["text"].split()) for f in frags)
    pad = 200
    tries = [lambda: [dict(f, x0=f["x0"] - pad, x1=f["x1"] - pad, y0=f["y0"] - pad, y1=f["y1"] - pad)
                      for f in _vision_once(ImageOps.expand(img, pad, 255), languages)]]
    if img.width >= 400 and img.height >= 60:
        tries.append(lambda: [{k: (v * 2 if k != "text" else v) for k, v in f.items()}
                              for f in _vision_once(img.resize((img.width // 2, img.height // 2), Image.LANCZOS),
                                                    languages)])
    n = words(best)
    for t in tries:
        other = t()
        if words(other) >= 1.25 * n + 2:
            best, n = other, words(other)
    return best


def _vision_once(image, languages) -> list[dict]:
    import Vision
    from Foundation import NSData
    from PIL import Image

    img = (image if isinstance(image, Image.Image) else Image.open(image)).convert("L")
    w, h = img.size
    buf = io.BytesIO()
    img.save(buf, "PNG")
    data = NSData.dataWithBytes_length_(buf.getvalue(), len(buf.getvalue()))
    req = Vision.VNRecognizeTextRequest.alloc().init()
    req.setRecognitionLevel_(Vision.VNRequestTextRecognitionLevelAccurate)
    req.setRecognitionLanguages_(list(languages))
    req.setUsesLanguageCorrection_(True)   # «11-bro» → «li-bro»; the hyphenated syllables stay as printed
    handler = Vision.VNImageRequestHandler.alloc().initWithData_options_(data, None)
    ok = handler.performRequests_error_([req], None)
    if isinstance(ok, tuple):
        ok = ok[0]
    out = []
    for r in (req.results() or []):
        cand = r.topCandidates_(1)
        if not cand or not len(cand):
            continue
        text = str(cand[0].string())
        box = r.boundingBox()   # normalized, origin at the bottom left
        x0 = box.origin.x * w
        x1 = (box.origin.x + box.size.width) * w
        y1 = (1 - box.origin.y) * h
        y0 = (1 - box.origin.y - box.size.height) * h
        out.append({"text": text, "x0": x0, "y0": y0, "x1": x1, "y1": y1})
    return out
