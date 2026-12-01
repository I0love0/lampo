import base64

import lampo.cli as cli


def _double_b64(s: str) -> str:
    return base64.b64encode(base64.b64encode(s.encode())).decode()


class _Res:
    status = "correct"
    detail = "ok"


def test_cli_submits_validated_flag(tmp_path, monkeypatch):
    calls = []
    monkeypatch.setattr(cli, "submit_flag", lambda cfg, flag, **k: (calls.append((cfg.platform, flag)), _Res())[1])
    rc = cli.main([
        _double_b64("flag{sub}"), "-o", str(tmp_path), "--flag-format", r"flag\{[^}]+\}",
        "--platform", "ctfd", "--submit-url", "http://c", "--challenge-id", "1", "--submit-token", "t",
    ])
    assert rc == 0
    assert ("ctfd", "flag{sub}") in calls


def test_cli_no_submit_without_platform(tmp_path, monkeypatch):
    calls = []
    monkeypatch.setattr(cli, "submit_flag", lambda cfg, flag, **k: calls.append(flag))
    rc = cli.main([_double_b64("flag{x}"), "-o", str(tmp_path), "--flag-format", r"flag\{[^}]+\}"])
    assert rc == 0
    assert calls == []


def test_cli_wordlist_dir_flag(tmp_path):
    rc = cli.main([
        _double_b64("flag{wl}"), "-o", str(tmp_path / "o"),
        "--flag-format", r"flag\{[^}]+\}", "--wordlist-dir", str(tmp_path),
    ])
    assert rc == 0
