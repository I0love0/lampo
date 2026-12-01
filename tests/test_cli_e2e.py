import base64

from lampo.cli import main


def _double_b64(s: str) -> str:
    inner = base64.b64encode(s.encode())
    return base64.b64encode(inner).decode()


def test_e2e_crypto_blob_solves(tmp_path, capsys):
    blob = _double_b64("flag{e2e}")
    rc = main([blob, "-o", str(tmp_path), "--flag-format", r"flag\{[^}]+\}"])
    out = capsys.readouterr().out
    assert rc == 0
    assert "flag{e2e}" in out
    assert "LAMPO_ASSIST" not in out  # nessuna traccia del seam IA
    assert (tmp_path / "report.md").exists()


def test_e2e_no_flag_exits_nonzero(tmp_path):
    assert main(["zzzz-nothing-here", "-o", str(tmp_path)]) == 2
