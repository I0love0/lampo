import asyncio

from lampo.units.services_scan import ServiceScanUnit
from lampo.recipes import load_recipes
from lampo.context import Ctx, Target, TargetKind
from lampo.provenance import Store
from lampo.flags import FlagMatcher
from lampo.config import RunConfig, Level

NMAP_FIXTURE = """Starting Nmap
PORT   STATE SERVICE VERSION
22/tcp open  ssh     OpenSSH 8.2p1
80/tcp open  http    Apache httpd 2.4.41
"""


def _ctx_ip(tmp_path, ip, runner):
    cfg = RunConfig.for_level(Level.SOLVE, outdir=tmp_path)
    return Ctx(
        Target(ip, TargetKind.IP), cfg, Store(tmp_path), runner, None,
        FlagMatcher(r"flag\{[^}]+\}"),
    )


def test_parses_ports_from_fixture(tmp_path):
    from conftest import FakeRunner

    fs = asyncio.run(ServiceScanUnit().run(_ctx_ip(tmp_path, "10.0.0.1", FakeRunner({"nmap": NMAP_FIXTURE}))))
    assert any(f.value.startswith("80/") and f.category == "services" for f in fs)
    assert any(f.value.startswith("22/") for f in fs)


def test_nmap_missing_reports_unavailable(tmp_path):
    from conftest import FakeRunner

    fs = asyncio.run(ServiceScanUnit().run(_ctx_ip(tmp_path, "10.0.0.1", FakeRunner(missing=True))))
    assert any("non disponibile" in f.rationale for f in fs)


def test_matches_only_ip_host(tmp_path):
    from conftest import FakeRunner

    assert ServiceScanUnit().matches(_ctx_ip(tmp_path, "10.0.0.1", FakeRunner())) is not None


def test_load_recipes(tmp_path):
    d = tmp_path / "recipes"
    d.mkdir()
    (d / "services.toml").write_text('[ssh]\nenum = ["hydra -h"]\n')
    r = load_recipes(d)
    assert r["ssh"]["enum"] == ["hydra -h"]
