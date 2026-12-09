import os

from app import desktop


def test_prepare_env_uses_user_data_dir(tmp_path, monkeypatch):
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))
    monkeypatch.delenv("REELCUT_STORAGE_DIR", raising=False)
    monkeypatch.delenv("HF_HOME", raising=False)
    data = desktop.prepare_env()
    assert data == tmp_path / "ReelCut"
    assert os.environ["REELCUT_STORAGE_DIR"] == str(tmp_path / "ReelCut" / "storage")
    assert (tmp_path / "ReelCut" / "storage").is_dir()


def test_prepare_env_adds_bundled_ffmpeg(tmp_path, monkeypatch):
    (tmp_path / "ffmpeg").mkdir()
    monkeypatch.setattr(desktop, "bundle_dir", lambda: tmp_path)
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "data"))
    desktop.prepare_env()
    assert os.environ["PATH"].split(os.pathsep)[0] == str(tmp_path / "ffmpeg")


def test_free_port_returns_usable_port():
    assert 0 < desktop.free_port(0) < 65536
