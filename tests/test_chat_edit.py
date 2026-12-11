"""Edit by asking, full auto edit and video ideas."""
from fastapi.testclient import TestClient

from app.core.models import ClipOut, JobOptions, JobStatus
from app.services import chat_edit, llm

CUR = JobOptions().model_dump(mode="json")


def test_offline_parser(monkeypatch):
    p = chat_edit.parse_offline
    assert p("remove the silences and add zoom, make it square", CUR) == {"remove_silence": True, "auto_zoom": True, "aspect": "1:1"}
    assert p("no emoji, bigger captions, hormozi style", CUR) == {"auto_emoji": False, "font_size": 92, "caption_style": "hormozi"}
    assert p("chup hatao aur hinglish captions top par", CUR)["remove_silence"] is True
    assert p("translate captions to spanish, 4k 60 fps", CUR) == {"translate_to": "es", "resolution": 2160, "fps": 60}
    assert p("captions at the top", CUR)["caption_position"] == "top"


def test_auto_edit_turns_on_the_chain():
    o = JobOptions(auto_edit=True)
    assert o.remove_silence and o.remove_fillers and o.auto_zoom and o.clean_audio and o.transition == "fade"
    assert not JobOptions().remove_silence


def test_edit_and_ideas_endpoints(tmp_path, monkeypatch):
    from app import pipeline
    from app.core import store
    from app.core.config import settings
    from app.main import app

    monkeypatch.setattr(settings, "storage_dir", tmp_path)
    monkeypatch.setattr(llm, "is_enabled", lambda: False)
    rendered = []
    monkeypatch.setattr(pipeline, "run_render", lambda job, spans: rendered.append(spans))
    job = store.create("upload:x.mp4", JobOptions())
    store.update(job, status=JobStatus.done, clips=[ClipOut(index=0, start=1, end=9, score=1, text="money money tips", title="T")])
    c = TestClient(app)
    r = c.post(f"/jobs/{job.id}/edit", json={"instruction": "remove silences and make it 16:9"})
    assert r.status_code == 202 and r.json()["changes"] == {"remove_silence": True, "aspect": "16:9"}
    assert rendered[0][0].start == 1 and store.get(job.id).options.aspect == "16:9"
    assert c.post(f"/jobs/{job.id}/edit", json={"instruction": "hello there"}).status_code in (409, 422)
    ideas = c.post(f"/jobs/{job.id}/ideas").json()
    assert len(ideas) == 5 and ideas[0]["script"]
