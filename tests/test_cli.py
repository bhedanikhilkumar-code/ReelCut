from app.cli import build_parser, main


def test_parser_defaults():
    args = build_parser().parse_args(["https://youtu.be/abcdefg"])
    assert args.clips == 3 and args.aspect == "9:16" and args.hook_title is True


def test_rejects_unknown_source(capsys):
    assert main(["not-a-file-or-link"]) == 2
    assert "Not a file or YouTube link" in capsys.readouterr().err


def test_playlist_runs_each_video(monkeypatch, tmp_path):
    import app.cli as cli

    monkeypatch.setattr(cli, "list_playlist", lambda url, n: [{"url": "https://youtu.be/aaaaaaa", "title": "A"},
                                                             {"url": "https://youtu.be/bbbbbbb", "title": "B"}])
    seen = []
    monkeypatch.setattr(cli, "process", lambda args: seen.append((args.source, args.out.name)) or 0)
    assert cli.main(["https://www.youtube.com/playlist?list=PLabcdefghij123", "-o", str(tmp_path)]) == 0
    assert seen == [("https://youtu.be/aaaaaaa", "video_01"), ("https://youtu.be/bbbbbbb", "video_02")]
