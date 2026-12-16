import shutil
import subprocess

import pytest

cv2 = pytest.importorskip("cv2")

from pathlib import Path  # noqa: E402

from app.services.face_tracker import choose_layout, face_focus_x, haar_file  # noqa: E402


def test_bundled_face_model_exists():
    # OpenCV 5 dropped CascadeClassifier and the bundled Haar cascades; face tracking (and the installer's
    # --check smoke test) needs both, so OpenCV stays on 4.x.
    assert hasattr(cv2, "CascadeClassifier")
    assert Path(haar_file()).exists()


@pytest.mark.skipif(shutil.which("ffmpeg") is None, reason="ffmpeg not installed")
def test_no_face_falls_back_to_card(tmp_path):
    src = tmp_path / "src.mp4"
    subprocess.run(
        ["ffmpeg", "-y", "-loglevel", "error", "-f", "lavfi", "-i", "color=c=blue:size=640x360:rate=10:duration=2", str(src)],
        check=True,
    )
    assert face_focus_x(src, 0, 2, samples=4) is None
    assert choose_layout(src, 0, 2) == ("card", 0.5)


def test_missing_file_returns_none(tmp_path):
    assert face_focus_x(tmp_path / "nope.mp4", 0, 1) is None
