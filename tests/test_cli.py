from app.cli import build_parser, main


def test_parser_defaults():
    args = build_parser().parse_args(["https://youtu.be/abcdefg"])
    assert args.clips == 3 and args.aspect == "9:16" and args.hook_title is True


def test_rejects_unknown_source(capsys):
    assert main(["not-a-file-or-link"]) == 2
    assert "Not a file or YouTube link" in capsys.readouterr().err
