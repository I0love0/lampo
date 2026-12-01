from pathlib import Path

from lampo.config import Level, RunConfig


def test_default_level_is_solve():
    cfg = RunConfig.for_level(Level.SOLVE, outdir=Path("/tmp/x"))
    assert cfg.level is Level.SOLVE
    assert cfg.concurrency == 8


def test_level_sets_concurrency():
    assert RunConfig.for_level(Level.SAFE, outdir=Path("/tmp/x")).concurrency == 4
    assert RunConfig.for_level(Level.AGGRESSIVE, outdir=Path("/tmp/x")).concurrency == 16


def test_wl_tier_override_and_fallback():
    assert RunConfig.for_level(Level.SOLVE, outdir=Path("x")).wl_tier() == "small"
    assert RunConfig.for_level(Level.AGGRESSIVE, outdir=Path("x")).wl_tier() == "large"
    assert RunConfig.for_level(Level.SOLVE, outdir=Path("x"), tier="large").wl_tier() == "large"
    assert RunConfig.for_level(Level.SOLVE, outdir=Path("x"), tier="huge").wl_tier() == "small"


def test_proxy_canonicalised_on_build():
    cfg = RunConfig.for_level(Level.SOLVE, outdir=Path("/tmp/x"), proxy="127.0.0.1")
    assert cfg.proxy == "http://127.0.0.1:8080"


def test_proxy_none_stays_none():
    cfg = RunConfig.for_level(Level.SOLVE, outdir=Path("/tmp/x"))
    assert cfg.proxy is None
