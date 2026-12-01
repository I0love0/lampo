from pathlib import Path

from lampo.config import Level, RunConfig


def test_default_level_is_solve():
    cfg = RunConfig.for_level(Level.SOLVE, outdir=Path("/tmp/x"))
    assert cfg.level is Level.SOLVE
    assert cfg.concurrency == 8


def test_level_sets_concurrency():
    assert RunConfig.for_level(Level.SAFE, outdir=Path("/tmp/x")).concurrency == 4
    assert RunConfig.for_level(Level.AGGRESSIVE, outdir=Path("/tmp/x")).concurrency == 16
