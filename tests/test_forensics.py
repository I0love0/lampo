import asyncio

from lampo.units.forensics import ForensicsUnit
from lampo.context import Ctx, Target, TargetKind
from lampo.provenance import Store
from lampo.flags import FlagMatcher
from lampo.config import RunConfig, Level


def _ctx(tmp_path, path, kind, runner):
    cfg = RunConfig.for_level(Level.SOLVE, outdir=tmp_path, flag_format=r"flag\{[^}]+\}")
    return Ctx(
        Target(str(path), TargetKind.FILE, kind), cfg, Store(tmp_path), runner, None,
        FlagMatcher(r"flag\{[^}]+\}"),
    )


def test_tshark_flag(tmp_path):
    from conftest import FakeRunner

    p = tmp_path / "c.pcap"
    p.write_bytes(b"\xd4\xc3\xb2\xa1" + b"\x00" * 20)
    runner = FakeRunner({"tshark": "1 0.0 HTTP GET flag{pcap}"})
    fs = asyncio.run(ForensicsUnit().run(_ctx(tmp_path, p, "PCAP", runner)))
    assert any(f.value == "flag{pcap}" for f in fs)


def test_binwalk_embedded_entry(tmp_path):
    from conftest import FakeRunner

    p = tmp_path / "blob.bin"
    p.write_bytes(b"\x00" * 40)
    fixture = (
        "DECIMAL       HEXADECIMAL     DESCRIPTION\n"
        "--------------------------------------------\n"
        "0             0x0             PNG image, 8 x 8\n"
        "120           0x78            Zip archive data, name: secret\n"
    )
    runner = FakeRunner({"binwalk": fixture})
    fs = asyncio.run(ForensicsUnit().run(_ctx(tmp_path, p, "UNKNOWN", runner)))
    assert any("Zip archive" in f.value for f in fs)


def test_tool_missing_reports_unavailable(tmp_path):
    from conftest import FakeRunner

    p = tmp_path / "blob.bin"
    p.write_bytes(b"\x00" * 40)
    fs = asyncio.run(ForensicsUnit().run(_ctx(tmp_path, p, "UNKNOWN", FakeRunner(missing=True))))
    assert any("non disponibile" in f.rationale for f in fs)
