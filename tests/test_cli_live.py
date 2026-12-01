import base64

from lampo.cli import main


def _double_b64(s: str) -> str:
    return base64.b64encode(base64.b64encode(s.encode())).decode()


def test_cli_prints_live_events(tmp_path, capsys):
    rc = main([_double_b64("flag{live}"), "-o", str(tmp_path), "--flag-format", r"flag\{[^}]+\}"])
    out = capsys.readouterr().out
    assert rc == 0
    assert "flag{live}" in out
    assert "[crypto]" in out  # evento 'finding' live mostrato durante la run
