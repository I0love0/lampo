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


def test_from_config_tolerates_bad_types(tmp_path):
    cfg = tmp_path / "wl.toml"
    cfg.write_text('dirs = "/tmp"\nroles = "nope"\n')  # dirs non-lista, roles non-tabella
    idx = WordlistIndex.from_config(config_path=cfg)  # non deve sollevare
    from pathlib import Path
    assert all(r != Path("/") for r in idx.roots)  # la stringa non viene iterata char-by-char
    cfg.write_text("dirs = 5\n[roles]\npasswords = 7\n")  # dirs int, override non-stringa
    idx2 = WordlistIndex.from_config(config_path=cfg)  # non deve sollevare
    assert "passwords" not in idx2.overrides


def test_from_config_extra_overrides_win(tmp_path):
    custom = tmp_path / "c.txt"
    custom.write_text("x\n")
    (tmp_path / "toml.txt").write_text("y\n")
    cfg = tmp_path / "wl.toml"
    cfg.write_text(f'[roles]\npasswords = "{tmp_path / "toml.txt"}"\n')
    idx = WordlistIndex.from_config(config_path=cfg, extra_overrides={"passwords": str(custom), "bad": 7})
    assert str(idx.get("passwords", "small")) == str(custom)  # extra_overrides vince sul toml
    assert "bad" not in idx.overrides


def test_from_config_tolerates_bad_extra_dirs(tmp_path):
    from pathlib import Path
    # stringa invece di lista: non va iterata char-by-char (niente root '/')
    idx = WordlistIndex.from_config(extra_dirs="/etc")
    assert all(r != Path("/") for r in idx.roots)
    # lista con elemento non-stringa: non deve sollevare
    idx2 = WordlistIndex.from_config(extra_dirs=[5, str(tmp_path)])
    assert isinstance(idx2, WordlistIndex)
