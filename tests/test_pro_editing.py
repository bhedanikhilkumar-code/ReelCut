"""Silence, filler, bad-take and text-based cuts."""
from fastapi.testclient import TestClient

from app.core.models import ClipSpan, JobOptions
from app.services import editing, pro
from app.services.transcriber import Word


def W(s, e, t):
    return Word(s, e, t)


WORDS = [W(0.0, 0.4, "so"), W(0.5, 0.8, "um"), W(2.5, 2.9, "this"), W(3.0, 3.3, "is"), W(3.4, 3.8, "it")]


def test_silence_cuts_long_pause_only():
    cuts = editing.silence_cuts(WORDS, 5.0, gap=0.6)
    assert (0.92, 2.38) in cuts and all(b - a > 0.05 for a, b in cuts)
    assert cuts[-1][1] == 5.0  # trailing silence


def test_filler_cuts():
    assert editing.filler_cuts(WORDS) == [(0.5, 0.8)]
    assert editing.filler_cuts([W(0, 1, "matlab")]) == []  # real words are never cut


def test_restart_detector():
    words = [W(0, .3, "the"), W(.35, .6, "best"), W(.65, .9, "way"), W(1.6, 1.9, "the"), W(1.95, 2.2, "best"),
             W(2.25, 2.5, "way"), W(2.55, 2.9, "is"), W(3.0, 3.2, "I"), W(3.25, 3.4, "I"), W(3.45, 3.8, "know")]
    cuts = editing.restart_cuts(words)
    assert (0, 1.6) in cuts and (3.0, 3.25) in cuts


def test_keep_ranges_and_remap():
    keep = editing.keep_ranges(5.0, [(1, 2), (1.5, 3)])
    assert keep == [(0.0, 1.0), (3.0, 5.0)]
    assert editing.remap_time(3.5, keep) == 1.5 and editing.remap_time(2, keep) is None
    ws = editing.remap_words(WORDS, keep)
    assert [w.text for w in ws] == ["so", "um", "is", "it"] and ws[2].start == 1.0


def test_plan_off_by_default_keeps_everything():
    plan = pro.plan_clip(JobOptions(), WORDS, 10, 15)
    assert plan.fx.keep is None and plan.words == WORDS and plan.duration == 5


def test_plan_with_all_cuts():
    opts = JobOptions(remove_silence=True, remove_fillers=True, remove_bad_takes=True)
    plan = pro.plan_clip(opts, WORDS, 10, 15, manual_cuts=[(13.4, 13.8)])
    assert plan.fx.keep[0][0] >= 10 and plan.duration < 3
    assert "um" not in [w.text for w in plan.words] and "it" not in [w.text for w in plan.words]


def test_span_accepts_cuts():
    assert ClipSpan(start=1, end=5, cuts=[(2, 3)]).cuts == [(2, 3)]


def test_transcript_endpoint(tmp_path, monkeypatch):
    from app.core import store
    from app.core.config import settings
    from app.main import app

    monkeypatch.setattr(settings, "storage_dir", tmp_path)
    job = store.create("upload:x.mp4", JobOptions())
    c = TestClient(app)
    assert c.get(f"/jobs/{job.id}/transcript").status_code == 404
    (store.job_dir(job.id) / "transcript.json").write_text('{"language":"en","duration":1,"segments":[]}')
    assert c.get(f"/jobs/{job.id}/transcript").json()["language"] == "en"
