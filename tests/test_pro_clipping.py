"""Viral score breakdown, clip types, prompt-to-clip, sound/emotion signal and re-run clipping."""
from fastapi.testclient import TestClient

from app.core.models import JobOptions, JobStatus
from app.services import ai_picker, llm
from app.services.selector import emotion_hits, select_clips, viral_breakdown
from app.services.transcriber import Segment, Transcript


def transcript():
    segs = [
        Segment(0, 20, "today we talk about the weather and some random things in general okay"),
        Segment(20, 40, "the pricing of our product is simple, the price is low and the offer is great"),
        Segment(40, 60, "haha that was so funny, what a joke! haha i cannot stop laughing!"),
        Segment(60, 80, "how to learn faster: three steps, why it works and the biggest mistake"),
    ]
    return Transcript("en", 80, segs)


def test_viral_breakdown_parts_and_tiers():
    v = viral_breakdown("Why is this the biggest secret? 3 steps to never fail. How it works, step by step.", 12, 0.8)
    assert set(v) == {"score", "tier", "hook", "pacing", "engagement"}
    assert v["score"] == round(0.4 * v["hook"] + 0.35 * v["pacing"] + 0.25 * v["engagement"])
    assert v["tier"] in {"High", "Medium", "Low"}
    flat = viral_breakdown("um so like um yeah", 20)
    assert flat["score"] < v["score"] and flat["tier"] == "Low"
    assert viral_breakdown("", 10)["score"] == 0


def test_prompt_and_type_steer_offline_picker(monkeypatch):
    monkeypatch.setattr(llm, "is_enabled", lambda: False)
    t = transcript()
    pick = lambda **kw: ai_picker.pick_clips(t, 1, 15, 25, **kw)[0][0].start  # noqa: E731
    assert pick(prompt="pricing and offers") == 20
    assert pick(clip_type="funny") == 40
    assert pick(clip_type="educational") == 60
    assert select_clips(t, 1, 15, 25, signal="emotion")[0].start == 40
    assert emotion_hits("haha so good!") == 3


def test_llm_prompt_mentions_type_and_request(monkeypatch):
    seen = {}

    def fake(system, user):
        seen["user"] = user
        return {"clips": [{"start": 20, "end": 40, "score": 9}]}

    monkeypatch.setattr(llm, "is_enabled", lambda: True)
    monkeypatch.setattr(llm, "chat_json", fake)
    clips, method = ai_picker.pick_clips(transcript(), 1, 15, 25, clip_type="product", prompt="pricing")
    assert method == "llm" and "pricing" in seen["user"] and "product" in seen["user"]


def test_defaults():
    o = JobOptions()
    assert (o.clip_type, o.clip_prompt, o.clip_signal) == ("auto", None, "speech")


def test_reselect_endpoint(tmp_path, monkeypatch):
    from app import pipeline
    from app.core import store
    from app.core.config import settings
    from app.main import app

    monkeypatch.setattr(settings, "storage_dir", tmp_path)
    monkeypatch.setattr(llm, "is_enabled", lambda: False)
    job = store.create("upload:x.mp4", JobOptions(clips=1, min_len=15, max_len=25))
    c = TestClient(app)
    assert c.post(f"/jobs/{job.id}/reselect", json={}).status_code == 409
    transcript().to_json(store.job_dir(job.id) / "transcript.json")
    store.update(job, status=JobStatus.done)
    r = c.post(f"/jobs/{job.id}/reselect", json={"clip_prompt": "funny joke"})
    assert r.status_code == 202
    j = c.get(f"/jobs/{job.id}").json()
    assert j["status"] == "awaiting_review" and j["clips"][0]["start"] == 40 and j["clips"][0]["viral"]["score"] > 0
    assert j["options"]["clip_prompt"] == "funny joke"
    assert pipeline.reselect  # exported
