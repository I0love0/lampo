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


def test_from_config_merges_dirs_and_role_override(tmp_path):
    (tmp_path / "sl/Discovery/Web-Content").mkdir(parents=True)
    (tmp_path / "sl/Discovery/Web-Content/common.txt").write_text("a\n")
    custom = tmp_path / "c"
    custom.mkdir()
    (custom / "p.txt").write_text("x\n")
    cfg = tmp_path / "wl.toml"
    cfg.write_text(f'dirs = ["{tmp_path / "sl"}"]\n[roles]\npasswords = "{custom / "p.txt"}"\n')
    idx = WordlistIndex.from_config(extra_dirs=[Path("/no/such/dir")], config_path=cfg)
    assert idx.get("web_dirs", "small").name == "common.txt"
    assert str(idx.get("passwords", "small")) == str(custom / "p.txt")  # override vince
