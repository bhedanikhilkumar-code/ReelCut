"""ZIP, EDL / FCPXML export, rename and collections."""
import io
import zipfile
from fractions import Fraction
from xml.etree import ElementTree

import pytest
from fastapi.testclient import TestClient

from app.core.models import ClipOut, JobOptions, JobStatus
from app.services import exporters


@pytest.fixture()
def setup(tmp_path, monkeypatch):
    from app.core import store
    from app.core.config import settings
    from app.main import app

    monkeypatch.setattr(settings, "storage_dir", tmp_path)
    job = store.create("upload:talk.mp4", JobOptions())
    clips = [ClipOut(index=0, start=10, end=40.5, score=1, text="a", title="First", posts={"x": "hi"}),
             ClipOut(index=1, start=60, end=90, score=1, text="b", title="Second")]
    d = store.job_dir(job.id) / "clips"
    d.mkdir(parents=True)
    (d / "clip_0.mp4").write_bytes(b"mp4")
    (d / "clip_0.srt").write_text("1")
    store.update(job, clips=clips, status=JobStatus.done, title="Talk")
    return TestClient(app), job


def test_edl_timecodes():
    e = exporters.edl("T", [(10, 40.5, "First"), (60, 90, "Second")], Fraction(25))
    assert "001  AX       V     C        00:00:10:00 00:00:40:12 01:00:00:00 01:00:30:12" in e
    assert "002" in e and "* FROM CLIP NAME: Second" in e


def test_fcpxml_is_valid_xml(tmp_path):
    x = exporters.fcpxml("T & co", tmp_path / "s.mp4", 120, [(10, 40, "A"), (60, 90, "B")], Fraction(30000, 1001))
    root = ElementTree.fromstring(x.split("\n", 2)[2])
    clips = root.findall(".//asset-clip")
    assert len(clips) == 2 and clips[1].get("offset").endswith("s") and root.get("version") == "1.9"


def test_zip_and_exports_api(setup):
    c, job = setup
    r = c.get(f"/jobs/{job.id}/zip")
    names = zipfile.ZipFile(io.BytesIO(r.content)).namelist()
    assert r.status_code == 200 and {"clip_1.mp4", "clip_1.srt", "clip_1.txt", "clips.json"} <= set(names)
    assert "--- x ---" in zipfile.ZipFile(io.BytesIO(r.content)).read("clip_1.txt").decode()
    assert c.get(f"/jobs/{job.id}/export.edl").text.startswith("TITLE: Talk")
    assert "<fcpxml" in c.get(f"/jobs/{job.id}/export.fcpxml").text
    assert c.get(f"/jobs/{job.id}/export.mov").status_code == 404


def test_rename_and_collections(setup):
    c, job = setup
    j = c.patch(f"/jobs/{job.id}", json={"title": "Podcast 12", "collection": "Podcasts", "clip_titles": {"1": "Better"}}).json()
    assert j["title"] == "Podcast 12" and j["collection"] == "Podcasts" and j["clips"][1]["title"] == "Better"
    assert c.get("/jobs/collections").json() == ["Podcasts"]
    assert len(c.get("/jobs?collection=Podcasts").json()) == 1 and c.get("/jobs?collection=Other").json() == []
    assert c.patch(f"/jobs/{job.id}", json={"collection": ""}).json()["collection"] is None
