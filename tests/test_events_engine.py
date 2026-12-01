import asyncio

from lampo.events import Event
from lampo.scheduler import Engine
from lampo.units import UnitRegistry, BaseUnit
from lampo.provenance import Finding, Store
from lampo.config import RunConfig, Level
from lampo.flags import FlagMatcher
from lampo.context import Ctx, Target, TargetKind


class _FlagUnit(BaseUnit):
    category = "crypto"
    cost = 1

    def matches(self, ctx):
        return 10

    async def run(self, ctx):
        return [Finding("flag{ev}", "crypto", "d", "c", None, "r", "TARGET", 0.0)]


def _ctx(tmp_path):
    cfg = RunConfig.for_level(Level.SOLVE, outdir=tmp_path)
    return Ctx(
        Target("blob", TargetKind.BLOB), cfg, Store(tmp_path), None, None,
        FlagMatcher(r"flag\{[^}]+\}"),
    )


def test_engine_emits_events(tmp_path):
    reg = UnitRegistry()
    reg.register(_FlagUnit)
    events: list[Event] = []
    ctx = _ctx(tmp_path)
    asyncio.run(Engine(reg, ctx.config, emit=events.append).run(ctx))
    kinds = [e.kind for e in events]
    assert "unit_start" in kinds
    assert "finding" in kinds
    assert "flag" in kinds
    assert kinds[-1] == "done"
    assert events[-1].data["flag"] == "flag{ev}"


def test_emit_none_still_works(tmp_path):
    reg = UnitRegistry()
    reg.register(_FlagUnit)
    ctx = _ctx(tmp_path)
    res = asyncio.run(Engine(reg, ctx.config).run(ctx))
    assert res.flag == "flag{ev}"
