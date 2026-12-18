"""A copy of a recorded video for WhatsApp and phones (pedido del usuario, «El Alfarero»).

The window records with MediaRecorder: the frames come at uneven times (28-82 ms apart, a
«variable frame rate») and the file is big (61 MB for 4 minutes). Played on the computer it is
fine; WhatsApp compresses it again and it comes out jumping («movidísimo»). The copy: exactly 30
frames a second, 1280×720, H.264 «main», AAC 44.1 kHz, the index at the start (+faststart),
~500 kbit/s (9 MB for those 4 minutes). Checked by the user on WhatsApp: fine.

ffmpeg comes from imageio-ffmpeg (a build of ffmpeg for each system, GPL, run as a separate
program); if it is missing, the one installed on the system, if any.
"""

from __future__ import annotations

import os
import shutil
import stat
import subprocess
import tempfile
from pathlib import Path

SUFFIX = " (WhatsApp)"


def ffmpeg() -> str | None:
    exe = None
    try:
        import imageio_ffmpeg

        exe = imageio_ffmpeg.get_ffmpeg_exe()
    except Exception:  # noqa: BLE001  (not installed, or no build for this system)
        exe = None
    exe = exe or shutil.which("ffmpeg")
    if exe and not os.access(exe, os.X_OK):   # a packaged copy may lose its «can run» mark
        try:
            os.chmod(exe, os.stat(exe).st_mode | stat.S_IXUSR)
        except OSError:
            copy = Path(tempfile.gettempdir()) / Path(exe).name
            shutil.copy2(exe, copy)
            os.chmod(copy, 0o755)
            exe = str(copy)
    return exe


def share_name(video: Path) -> Path:
    return video.with_name(f"{video.stem}{SUFFIX}.mp4")


def make_share_copy(video: str | Path, timeout: float = 1800) -> Path | None:
    """Writes «<name> (WhatsApp).mp4» next to the video. None if there is no ffmpeg or it failed."""
    video = Path(video)
    exe = ffmpeg()
    if not exe or not video.is_file():
        return None
    dest = share_name(video)
    part = dest.with_name(dest.stem + ".part.mp4")
    cmd = [exe, "-v", "error", "-y", "-i", str(video),
           "-vf", "fps=30,scale=1280:720:flags=lanczos:force_original_aspect_ratio=decrease,"
                  "pad=1280:720:(ow-iw)/2:(oh-ih)/2,format=yuv420p",
           "-c:v", "libx264", "-profile:v", "main", "-preset", "medium", "-crf", "26",
           "-maxrate", "500k", "-bufsize", "1000k", "-g", "60",
           "-c:a", "aac", "-b:a", "96k", "-ar", "44100", "-movflags", "+faststart", str(part)]
    try:
        done = subprocess.run(cmd, capture_output=True, timeout=timeout)
    except (OSError, subprocess.TimeoutExpired):
        part.unlink(missing_ok=True)
        return None
    if done.returncode != 0 or not part.is_file() or part.stat().st_size < 1000:
        part.unlink(missing_ok=True)
        return None
    part.replace(dest)
    return dest
