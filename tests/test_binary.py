import asyncio

from lampo.units.binary import BinaryTriageUnit
from lampo.context import Ctx, Target, TargetKind
from lampo.provenance import Store
from lampo.flags import FlagMatcher
from lampo.config import RunConfig, Level


def _ctx(tmp_path, path, runner):
    cfg = RunConfig.for_level(Level.SOLVE, outdir=tmp_path, flag_format=r"flag\{[^}]+\}")
    return Ctx(
        Target(str(path), TargetKind.FILE, "ELF"), cfg, Store(tmp_path), runner, None,
        FlagMatcher(r"flag\{[^}]+\}"),
    )


def _elf(tmp_path):
    p = tmp_path / "a.bin"
    p.write_bytes(b"\x7fELF" + b"\x00" * 20)
    return p


def test_strings_flag(tmp_path):
    from conftest import FakeRunner

    runner = FakeRunner({"strings": "libc_start\nflag{bin}\nmain"})
    fs = asyncio.run(BinaryTriageUnit().run(_ctx(tmp_path, _elf(tmp_path), runner)))
    assert any(f.value == "flag{bin}" for f in fs)


def test_checksec_info_and_no_exploit(tmp_path):
    from conftest import FakeRunner

    runner = FakeRunner({"checksec": "RELRO: Full\nCanary: yes\nNX: enabled\nPIE: yes"})
    fs = asyncio.run(BinaryTriageUnit().run(_ctx(tmp_path, _elf(tmp_path), runner)))
    assert any(f.tool == "checksec" for f in fs)
    used = {c[0] for c in runner.calls}
    assert used <= {"file", "checksec", "strings", "nm", "radare2"}  # solo triage, nessun exploit


def test_tool_missing_reports_unavailable(tmp_path):
    from conftest import FakeRunner

    fs = asyncio.run(BinaryTriageUnit().run(_ctx(tmp_path, _elf(tmp_path), FakeRunner(missing=True))))
    assert any("non disponibile" in f.rationale for f in fs)
