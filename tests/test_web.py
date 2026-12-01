import asyncio

from lampo.units.web_probe import WebProbeUnit
from lampo.context import Ctx, Target, TargetKind
from lampo.provenance import Store
from lampo.flags import FlagMatcher
from lampo.wordlists import WordlistIndex
from lampo.config import RunConfig, Level

FEROX_FIXTURE = """200      GET        3l       10w      120c http://h/admin
301      GET        2l        5w       90c http://h/login
"""
WHATWEB_FIXTURE = "http://h/ [200 OK] Apache[2.4.41]\n"


def _ctx_url(tmp_path, url, runner, cookie=None):
    (tmp_path / "Discovery/Web-Content").mkdir(parents=True, exist_ok=True)
    (tmp_path / "Discovery/Web-Content/common.txt").write_text("admin\nlogin\n")
    out = tmp_path / "out"
    out.mkdir(exist_ok=True)
    cfg = RunConfig.for_level(Level.SOLVE, outdir=out, url=url, cookie=cookie)
    return Ctx(
        Target(url, TargetKind.URL), cfg, Store(out), runner,
        WordlistIndex.discover([tmp_path]), FlagMatcher(r"flag\{[^}]+\}"),
    )


def test_discovers_path_and_uses_cookie(tmp_path):
    from conftest import FakeRunner

    runner = FakeRunner(
        {"whatweb": WHATWEB_FIXTURE, "feroxbuster": FEROX_FIXTURE, "ffuf": "", "nuclei": ""}
    )
    ctx = _ctx_url(tmp_path, "http://h/", runner, cookie="SESS=1")
    fs = asyncio.run(WebProbeUnit().run(ctx))
    assert any(f.value == "/admin" for f in fs)
    assert "SESS=1" in runner.all_cmds_str()


def test_matches_url(tmp_path):
    from conftest import FakeRunner

    assert WebProbeUnit().matches(_ctx_url(tmp_path, "http://h/", FakeRunner())) is not None
