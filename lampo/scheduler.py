"""Motore: esegue le unit in parallelo con priorita'/costo, early-exit sul primo
flag *validato* e deadline opzionale (report "anytime").

- Concorrenza limitata da `config.concurrency` (deriva dal --level).
- Un flag conta solo se validato (sorgente TARGET): allora si impedisce l'avvio
  di nuove unit costose (cost >= COSTLY) e si ritorna.
- `config.max_time`: oltre la deadline non si avviano nuove unit e le pendenti
  vengono annullate; si ritorna il meglio-finora.
"""

from __future__ import annotations

import asyncio
import time
from dataclasses import dataclass

from lampo.provenance import Finding

COSTLY = 3  # soglia: unit con cost >= COSTLY sono "costose"


@dataclass
class RunResult:
    findings: list[Finding]
    flag: str | None
    stopped_early: bool


class Engine:
    def __init__(self, registry, config):
        self.registry = registry
        self.config = config

    async def run(self, ctx) -> RunResult:
        units = self.registry.applicable(ctx)
        sem = asyncio.Semaphore(max(1, self.config.concurrency))
        stop = asyncio.Event()
        flag_box: dict[str, str | None] = {"flag": None}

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
                try:
                    findings = await unit.run(ctx)
                except Exception:
                    findings = []
            for f in findings:
                ctx.store.add(f)
                for cand in ctx.flags.scan(f.value, f.source):
                    if cand.validated:
                        flag_box["flag"] = cand.value
                        stop.set()

        tasks = [asyncio.create_task(worker(u)) for _, u in units]
        if tasks:
            if deadline is not None:
                timeout = max(0.0, deadline - time.monotonic())
                _, pending = await asyncio.wait(tasks, timeout=timeout)
                for t in pending:
                    t.cancel()
                if pending:
                    await asyncio.gather(*pending, return_exceptions=True)
            else:
                await asyncio.gather(*tasks)

        return RunResult(ctx.store.all(), flag_box["flag"], stop.is_set())
