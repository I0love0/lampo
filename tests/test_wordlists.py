from pathlib import Path

from lampo.wordlists import WordlistIndex


def test_discover_ignores_missing_root_and_resolves(tmp_path):
    (tmp_path / "Discovery/Web-Content").mkdir(parents=True)
    (tmp_path / "Discovery/Web-Content/common.txt").write_text("admin\n")
    idx = WordlistIndex.discover([tmp_path, Path("/no/such/dir")])
    got = idx.get("web_dirs", "small")
    assert got is not None
    assert got.name == "common.txt"


def test_missing_purpose_returns_none(tmp_path):
    idx = WordlistIndex.discover([tmp_path])
    assert idx.get("web_dirs", "small") is None
