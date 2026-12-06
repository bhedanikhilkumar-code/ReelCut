from app.services.selector import score_text, select_clips
from app.services.transcriber import Segment, Transcript


def make_transcript(texts, seg_len=10.0):
    segs = [Segment(start=i * seg_len, end=(i + 1) * seg_len, text=t) for i, t in enumerate(texts)]
    return Transcript(language="hi", duration=len(texts) * seg_len, segments=segs)


def test_hooks_score_higher_than_fillers():
    strong = score_text("Sabse badi galti kya hai? 3 cheezein jo kabhi mat karna", 10)
    weak = score_text("um toh basically haan acha matlab", 10)
    assert strong > weak


def test_select_returns_non_overlapping_clips_in_range():
    texts = ["normal baat"] * 6 + ["Sabse badi galti kya hai? 5 secret tips"] * 3 + ["normal baat"] * 6
    clips = select_clips(make_transcript(texts), count=2, min_len=20, max_len=40)
    assert 1 <= len(clips) <= 2
    for c in clips:
        assert 20 <= c.duration <= 40
    for a, b in zip(clips, clips[1:]):
        assert a.end <= b.start
    assert any("galti" in c.text for c in clips)


def test_gujarati_hooks_detected():
    assert score_text("સૌથી મોટી ભૂલ કેમ થાય છે?", 5) > score_text("આજે હવામાન સારું છે", 5)
