import subprocess

import pytest

from omr_coral.gui.share_video import ffmpeg, make_share_copy


def test_share_copy_is_steady_and_small(tmp_path):
    exe = ffmpeg()
    if not exe:
        pytest.skip("no ffmpeg")
    src = tmp_path / "v.mp4"
    subprocess.run([exe, "-v", "error", "-f", "lavfi", "-i", "testsrc=size=1920x1080:rate=24:duration=2",
                    "-f", "lavfi", "-i", "sine=frequency=440:duration=2", "-shortest", str(src)], check=True)
    out = make_share_copy(src)
    assert out and out.name == "v (WhatsApp).mp4" and out.stat().st_size > 1000
    probe = subprocess.run([exe, "-hide_banner", "-i", str(out)], capture_output=True, text=True).stderr
    assert "1280x720" in probe and "30 fps" in probe and "aac" in probe
