"""Motore: esegue le unit in parallelo con priorita'/costo, early-exit sul primo
flag *validato* e deadline opzionale (report "anytime").

- Concorrenza limitata da `config.concurrency` (deriva dal --level).
- Un flag conta solo se validato (sorgente TARGET). Allora: non si avviano nuove
  unit costose e quelle costose GIA' IN VOLO vengono annullate (cancellazione
  cooperativa); il lavoro economico puo' chiudere.
- `config.max_time`: oltre la deadline non si avviano nuove unit e le pendenti
  vengono annullate; si ritorna il meglio-finora.
"""

from __future__ import annotations

import asyncio
import time
from dataclasses import dataclass

from lampo.events import Event
from lampo.provenance import Finding
from lampo.proxy import proxy_reachable

COSTLY = 3  # soglia: unit con cost >= COSTLY sono "costose" (annullabili su flag)


@dataclass
class RunResult:
    findings: list[Finding]
    flag: str | None
    stopped_early: bool


class Engine:
    def __init__(self, registry, config, emit=None):
        self.registry = registry
        self.config = config
        self._emit = emit

    async def run(self, ctx) -> RunResult:
        sel = getattr(self.config, "select_units", None)
        units = self.registry.select(sel) if sel else self.registry.applicable(ctx)
        sem = asyncio.Semaphore(max(1, self.config.concurrency))
        stop = asyncio.Event()
        flag_box: dict[str, str | None] = {"flag": None}

        def emit_ev(kind, **data):
            if self._emit is not None:
                self._emit(Event(kind, data))

        # Guard "soft" del proxy: se e' impostato ma non in ascolto (Burp spento),
        # lo segnala come nota META e prosegue comunque la run.
        if ctx.config.proxy and not await proxy_reachable(ctx.config.proxy):
            hostport = ctx.config.proxy.split("://", 1)[-1]
            f = Finding(
                value=f"proxy non raggiungibile — avvia Burp su {hostport}",
                category="meta", tool="proxy", command="", output_ref=None,
                rationale="proxy impostato ma non raggiungibile", source="META",
                ts=time.time(),
            )
            ctx.store.add(f)
            emit_ev("finding", value=f.value, category=f.category, tool=f.tool)

        deadline: float | None = None
        if self.config.max_time is not None:
            deadline = time.monotonic() + self.config.max_time

        def _blocked(unit) -> bool:
            if stop.is_set() and unit.cost >= COSTLY:
                return True
            if deadline is not None and time.monotonic() >= deadline:
                return True
            return False

        async def worker(unit):
            if _blocked(unit):
                return
            async with sem:
                if _blocked(unit):
                    return
                emit_ev("unit_start", category=unit.category, cost=unit.cost)
                try:
                    findings = await unit.run(ctx)
                except asyncio.CancelledError:
                    raise
                except Exception:
                    findings = []
            for f in findings:
                ctx.store.add(f)
                emit_ev("finding", value=f.value, category=f.category, tool=f.tool)
                for cand in ctx.flags.scan(f.value, f.source):
                    if cand.validated:
                        flag_box["flag"] = cand.value
                        stop.set()
                        emit_ev("flag", value=cand.value)
            emit_ev("unit_done", category=unit.category)

        tasks = [asyncio.create_task(worker(u)) for _, u in units]
        task_cost = {t: u.cost for (_, u), t in zip(units, tasks)}
        pending = set(tasks)
        try:
            while pending:
                timeout = None
                if deadline is not None:
                    timeout = max(0.0, deadline - time.monotonic())
                done, pending = await asyncio.wait(
                    pending, timeout=timeout, return_when=asyncio.FIRST_COMPLETED
                )
                if not done:  # deadline scaduta: taglia e consegna il meglio-finora
                    for t in pending:
                        t.cancel()
                    break
                if stop.is_set():
                    # annulla il lavoro costoso ancora in volo; quello economico chiude
                    for t in list(pending):
                        if task_cost[t] >= COSTLY:
                            t.cancel()
        except asyncio.CancelledError:
            # Annullati dall'esterno (es. "Annulla" dalla UI): propaga il cancel ai
            # worker, cosi' ToolRunner uccide i sottoprocessi in volo. Senza questo il
            # motore aspetterebbe la fine naturale dei tool e lascerebbe orfani.
            for t in tasks:
                if not t.done():
                    t.cancel()
            raise
        finally:
            if tasks:
                await asyncio.gather(*tasks, return_exceptions=True)

        emit_ev("done", flag=flag_box["flag"])
        return RunResult(ctx.store.all(), flag_box["flag"], stop.is_set())
