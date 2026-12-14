from app.cli import build_parser, main


def test_parser_defaults():
    args = build_parser().parse_args(["https://youtu.be/abcdefg"])
    assert args.clips == 3 and args.aspect == "9:16" and args.hook_title is True


def test_rejects_unknown_source(capsys):
    assert main(["not-a-file-or-link"]) == 2
    assert "Not a file or video link" in capsys.readouterr().err


def test_playlist_runs_each_video(monkeypatch, tmp_path):
    import app.cli as cli

    monkeypatch.setattr(cli, "list_playlist", lambda url, n: [{"url": "https://youtu.be/aaaaaaa", "title": "A"},
                                                             {"url": "https://youtu.be/bbbbbbb", "title": "B"}])
    seen = []
    monkeypatch.setattr(cli, "process", lambda args: seen.append((args.source, args.out.name)) or 0)
    assert cli.main(["https://www.youtube.com/playlist?list=PLabcdefghij123", "-o", str(tmp_path)]) == 0
    assert seen == [("https://youtu.be/aaaaaaa", "video_01"), ("https://youtu.be/bbbbbbb", "video_02")]


def _fake_run(status="done", clips=1):
    from app.core import store
    from app.core.models import ClipOut, JobStatus

    def run(job):
        d = store.job_dir(job.id) / "clips"
        d.mkdir(parents=True, exist_ok=True)
        job.clips = []
        for i in range(clips):
            (d / f"clip_{i}.mp4").write_bytes(b"v")
            (d / f"clip_{i}.srt").write_text("1\n")
            job.clips.append(ClipOut(index=i, start=0, end=5, score=1, text="t", title=f"T{i}", hashtags=["#a"]))
        return store.update(job, status=JobStatus(status), error=None if status == "done" else "boom",
                            method="heuristic")

    return run


def test_process_local_file_copies_clips(monkeypatch, tmp_path):
    import json

    import app.cli as cli
    from app.core.config import settings

    monkeypatch.setattr(settings, "storage_dir", tmp_path / "storage")
    monkeypatch.setattr(cli.pipeline, "run", _fake_run())
    src = tmp_path / "talk.mp4"
    src.write_bytes(b"video")
    music = tmp_path / "bed.mp3"
    music.write_bytes(b"mp3")
    out = tmp_path / "out"
    assert main([str(src), "-o", str(out), "--music", str(music)]) == 0
    assert (out / "clip_1.mp4").exists() and (out / "clip_1.srt").exists()
    assert json.loads((out / "clips.json").read_text())[0]["title"] == "T0"
    assert (settings.storage_dir / "music" / "bed.mp3").exists()


def test_process_link_failure_and_publish(monkeypatch, tmp_path, capsys):
    import app.cli as cli
    from app.core.config import settings

    monkeypatch.setattr(settings, "storage_dir", tmp_path / "storage")
    monkeypatch.setattr(cli.pipeline, "run", _fake_run(status="failed"))
    assert main(["https://youtu.be/abcdefgh", "-o", str(tmp_path / "o1")]) == 1
    assert "Failed: boom" in capsys.readouterr().err

    monkeypatch.setattr(cli.pipeline, "run", _fake_run(clips=2))
    calls = []

    def upload(path, title, desc, tags, privacy, lang):
        calls.append(title)
        if title == "T1":
            raise cli.publisher.PublishError("quota")
        return type("R", (), {"url": "https://youtu.be/new"})()

    monkeypatch.setattr(cli.publisher, "upload_short", upload)
    assert main(["https://youtu.be/abcdefgh", "-o", str(tmp_path / "o2"), "--publish", "private"]) == 0
    out = capsys.readouterr()
    assert calls == ["T0", "T1"] and "published: https://youtu.be/new" in out.out and "publish failed: quota" in out.err


def test_auth_youtube(monkeypatch, tmp_path, capsys):
    import app.cli as cli

    monkeypatch.setattr(cli.publisher, "authorize", lambda p: tmp_path / "token.json")
    assert main(["auth-youtube", "--client-secrets", str(tmp_path / "s.json")]) == 0
    assert "YouTube connected" in capsys.readouterr().out
