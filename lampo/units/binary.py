"""Unit binary/reversing ASSISTITA: triage con file/checksec/strings/nm/radare2.

Raccoglie informazioni (tipo, protezioni, simboli) ed eventuali flag nelle stringhe;
NON tenta exploit. Tool mancante → "non disponibile" (META).
"""

from __future__ import annotations

import time

from lampo.context import TargetKind
from lampo.harvest import harvest_flags, unavailable
from lampo.provenance import Finding
from lampo.units import BaseUnit, register


@register
class BinaryTriageUnit(BaseUnit):
    category = "binary"
    cost = 2

    def matches(self, ctx) -> int | None:
        if ctx.target.kind is TargetKind.FILE and ctx.target.file_kind in {"ELF", "PE"}:
            return 7
        return None

    async def run(self, ctx) -> list[Finding]:
        path = ctx.target.path
        findings: list[Finding] = []

        cmd = ["file", str(path)]
        res = await ctx.runner.run(cmd, timeout=30)
        if res.missing:
            findings.append(unavailable(cmd, "binary"))
        elif res.stdout.strip():
            findings.append(Finding(res.stdout.strip()[:120], "binary", "file", " ".join(cmd), None, "tipo di file", "TARGET", time.time()))

        cmd = ["checksec", "--file=" + str(path)]
        res = await ctx.runner.run(cmd, timeout=30)
        if res.missing:
            findings.append(unavailable(cmd, "binary"))
        elif res.stdout.strip():
            findings.append(Finding("protezioni", "binary", "checksec", " ".join(cmd), None, res.stdout.strip()[:200], "TARGET", time.time()))

        cmd = ["strings", "-n", "6", str(path)]
        res = await ctx.runner.run(cmd, timeout=60)
        if res.missing:
            findings.append(unavailable(cmd, "binary"))
        else:
            findings += harvest_flags(ctx, res.stdout, "strings", cmd)

        cmd = ["nm", str(path)]
        res = await ctx.runner.run(cmd, timeout=30)
        if res.missing:
            findings.append(unavailable(cmd, "binary"))
        elif res.stdout.strip():
            syms = [ln for ln in res.stdout.splitlines() if ln.strip()]
            findings.append(Finding(f"{len(syms)} simboli", "binary", "nm", " ".join(cmd), None, "tabella dei simboli", "TARGET", time.time()))

        # radare2: stringhe (izz) + funzioni (afl) — solo analisi, nessun exploit
        cmd = ["radare2", "-q", "-A", "-c", "izz;afl", str(path)]
        res = await ctx.runner.run(cmd, timeout=120)
        if res.missing:
            findings.append(unavailable(cmd, "binary"))
        else:
            findings += harvest_flags(ctx, res.stdout, "radare2", cmd)

        return findings
