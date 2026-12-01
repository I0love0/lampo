import asyncio

from lampo.scheduler import Engine
from lampo.units import UnitRegistry, BaseUnit
from lampo.provenance import Finding, Store
from lampo.config import DEFAULT_FLAG_RE, RunConfig, Level
from lampo.flags import FlagMatcher
from lampo.context import Ctx, Target, TargetKind

RAN: list[str] = []


class Cheap(BaseUnit):
    category = "crypto"
    cost = 1

    def matches(self, ctx):
        return 10

    async def run(self, ctx):
        RAN.append("cheap")
        return [Finding("flag{x}", "crypto", "decoder", "chain", None, "decoded", "TARGET", 0.0)]


class CheapInput(BaseUnit):
    category = "web"
    cost = 1

    def matches(self, ctx):
        return 10

    async def run(self, ctx):
        RAN.append("cheap-input")
        return [Finding("flag{x}", "web", "ffuf", "cmd", None, "da wordlist", "OUR_INPUT", 0.0)]


class Costly(BaseUnit):
    category = "services"
    cost = 5

    def matches(self, ctx):
        return 9

    async def run(self, ctx):
        RAN.append("costly")
        await asyncio.sleep(0.01)
        return []


def _ctx(tmp_path, **cfgover):
    cfg = RunConfig.for_level(Level.SOLVE, outdir=tmp_path, **cfgover)
    return Ctx(
        Target("blob", TargetKind.BLOB), cfg, Store(tmp_path), None, None,
        FlagMatcher(r"flag\{[^}]+\}"),
    )


def test_validated_flag_stops_pending_costly_units(tmp_path):
    RAN.clear()
    reg = UnitRegistry()
    reg.register(Cheap)
    reg.register(Costly)
    ctx = _ctx(tmp_path, concurrency=1)
    res = asyncio.run(Engine(reg, ctx.config).run(ctx))
    assert res.flag == "flag{x}"
    assert res.stopped_early is True
    assert "costly" not in RAN


def test_input_sourced_flag_does_not_stop(tmp_path):
    RAN.clear()
    reg = UnitRegistry()
    reg.register(CheapInput)
    reg.register(Costly)
    ctx = _ctx(tmp_path, concurrency=1)
    res = asyncio.run(Engine(reg, ctx.config).run(ctx))
    assert res.flag is None
    assert res.stopped_early is False
    assert "costly" in RAN


def test_max_time_cuts_off(tmp_path):
    RAN.clear()
    reg = UnitRegistry()
    reg.register(Cheap)
    ctx = _ctx(tmp_path, max_time=0)
    res = asyncio.run(Engine(reg, ctx.config).run(ctx))
    assert res.flag is None
    assert "cheap" not in RAN


def test_validated_flag_cancels_inflight_costly(tmp_path):
    import time as _t

    RAN.clear()

    class SlowCostly(BaseUnit):
        category = "services"
        cost = 3

        def matches(self, ctx):
            return 5

        async def run(self, ctx):
            RAN.append("slow-start")
            await asyncio.sleep(2.0)
            RAN.append("slow-end")
            return []

    class FastFlag(BaseUnit):
        category = "crypto"
        cost = 1

        def matches(self, ctx):
            return 10

        async def run(self, ctx):
            await asyncio.sleep(0.01)
            return [Finding("flag{y}", "crypto", "d", "c", None, "r", "TARGET", 0.0)]

    reg = UnitRegistry()
    reg.register(SlowCostly)
    reg.register(FastFlag)
    ctx = _ctx(tmp_path, concurrency=4)
    t0 = _t.monotonic()
    res = asyncio.run(Engine(reg, ctx.config).run(ctx))
    dt = _t.monotonic() - t0
    assert res.flag == "flag{y}"
    assert "slow-start" in RAN
    assert "slow-end" not in RAN
    assert dt < 1.0


def test_cancel_engine_kills_inflight_subprocess(tmp_path):
    import subprocess
    import time as _t

    from lampo.runner import ToolRunner

    class _Sleeper(BaseUnit):
        category = "services"
        cost = 3

        def matches(self, ctx):
            return 5

        async def run(self, ctx):
            await ctx.runner.run(["sleep", "4"], timeout=120)
            return []

    reg = UnitRegistry()
    reg.register(_Sleeper)
    cfg = RunConfig.for_level(Level.SOLVE, outdir=tmp_path)
    ctx = Ctx(
        Target("10.0.0.1", TargetKind.IP), cfg, Store(tmp_path), ToolRunner(), None,
        FlagMatcher(r"flag\{[^}]+\}"),
    )

    async def scenario():
        t = asyncio.create_task(Engine(reg, cfg).run(ctx))
        await asyncio.sleep(0.4)
        t0 = _t.monotonic()
        t.cancel()
        try:
            await t
        except asyncio.CancelledError:
            pass
        return _t.monotonic() - t0

    dt = asyncio.run(scenario())
    _t.sleep(0.1)
    leftover = subprocess.run(["pgrep", "-f", "sleep 4"], capture_output=True, text=True).stdout.strip()
    assert dt < 1.5          # il cancel chiude in fretta, non aspetta i 4s
    assert leftover == ""    # nessun sottoprocesso orfano


# ---- Phase C: guard di raggiungibilita' del proxy ----

class _EmptyRegistry:
    """Registry minimale: nessuna unit applicabile (la run non lancia nulla)."""

    def applicable(self, ctx):
        return []

    def select(self, names):
        return []


def _ctx_blob(tmp_path, **cfgover):
    from lampo.runner import ToolRunner
    from lampo.wordlists import WordlistIndex

    cfg = RunConfig.for_level(Level.SOLVE, outdir=tmp_path, **cfgover)
    ctx = Ctx(
        Target("blob", TargetKind.BLOB), cfg, Store(tmp_path),
        ToolRunner(cache={}), WordlistIndex.discover([]), FlagMatcher(DEFAULT_FLAG_RE),
    )
    return ctx


def test_proxy_unreachable_emits_meta_finding(tmp_path):
    events = []
    ctx = _ctx_blob(tmp_path, proxy="127.0.0.1:1")  # porta chiusa
    engine = Engine(_EmptyRegistry(), ctx.config, emit=lambda e: events.append(e))
    res = asyncio.run(engine.run(ctx))

    metas = [f for f in res.findings if "proxy non raggiungibile" in f.value]
    assert metas
    assert metas[0].source == "META"
    assert metas[0].tool == "proxy"
    assert "127.0.0.1:1" in metas[0].value  # host:porta calcolati dal proxy
    assert any(
        e.kind == "finding" and "proxy non raggiungibile" in (e.data.get("value") or "")
        for e in events
    )


def test_proxy_reachable_no_meta_finding(tmp_path):
    async def scenario():
        server = await asyncio.start_server(lambda r, w: None, "127.0.0.1", 0)
        port = server.sockets[0].getsockname()[1]
        try:
            ctx = _ctx_blob(tmp_path, proxy=f"127.0.0.1:{port}")
            return await Engine(_EmptyRegistry(), ctx.config).run(ctx)
        finally:
            server.close()
            await server.wait_closed()

    res = asyncio.run(scenario())
    assert not any("proxy non raggiungibile" in f.value for f in res.findings)


def test_proxy_none_no_meta_finding(tmp_path):
    ctx = _ctx_blob(tmp_path)
    res = asyncio.run(Engine(_EmptyRegistry(), ctx.config).run(ctx))
    assert not any("proxy non raggiungibile" in f.value for f in res.findings)


def test_select_units_forces_chosen(tmp_path):
    RAN.clear()

    class Only(BaseUnit):
        category = "crypto"
        cost = 1

        def matches(self, ctx):
            return None  # NON applicabile da solo

        async def run(self, ctx):
            RAN.append("only")
            return [Finding("flag{sel}", "crypto", "d", "c", None, "r", "TARGET", 0.0)]

    class Other(BaseUnit):
        category = "web"
        cost = 1

        def matches(self, ctx):
            return 10

        async def run(self, ctx):
            RAN.append("other")
            return []

    reg = UnitRegistry()
    reg.register(Only)
    reg.register(Other)
    cfg = RunConfig.for_level(Level.SOLVE, outdir=tmp_path, select_units=["Only"])
    ctx = Ctx(Target("blob", TargetKind.BLOB), cfg, Store(tmp_path), None, None, FlagMatcher(r"flag\{[^}]+\}"))
    res = asyncio.run(Engine(reg, cfg).run(ctx))
    assert "only" in RAN and "other" not in RAN
    assert res.flag == "flag{sel}"
