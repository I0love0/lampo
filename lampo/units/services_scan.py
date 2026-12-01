"""Unit servizi: scoperta porte con nmap a due fasi (veloce poi completa).

La scoperta non e' invasiva: gira a ogni livello. L'enumerazione/brute suggerita
dalle ricette e' lasciata ai livelli piu' spinti (fuori dalla v1).
"""

from __future__ import annotations

import re
import time

from lampo.context import TargetKind
from lampo.flags import validated_flags_from_output
from lampo.provenance import Finding
from lampo.units import BaseUnit, register

# "80/tcp open  http    Apache httpd 2.4.41"
_PORT_RE = re.compile(r"^(\d+)/(tcp|udp)\s+open\s+(\S+)(?:\s+(.*))?$", re.MULTILINE)
_FAST = ["-T4", "-F", "--open", "-sV"]
_FULL = ["-p-", "--open", "-sV", "-T4"]


@register
class ServiceScanUnit(BaseUnit):
    category = "services"
    cost = 3  # nmap -p- e' costoso: annullabile dall'early-exit quando arriva un flag

    def matches(self, ctx) -> int | None:
        return 9 if ctx.target.kind in (TargetKind.IP, TargetKind.HOST) else None

    async def run(self, ctx) -> list[Finding]:
        target = ctx.target.raw
        findings: list[Finding] = []
        seen: set[str] = set()

        for phase in (_FAST, _FULL):
            cmd = ["nmap", *phase, target]
            res = await ctx.runner.run(cmd, timeout=600)
            if res.missing:
                return [
                    Finding(
                        f"nmap/{target}", "services", "nmap", " ".join(cmd), None,
                        "nmap non disponibile: installare nmap", "META", time.time(),
                    )
                ]
            ref = ctx.store.save_output(f"nmap-{phase[0].lstrip('-')}.txt", res.stdout.encode())
            for m in _PORT_RE.finditer(res.stdout):
                port, proto, svc, ver = m.group(1), m.group(2), m.group(3), (m.group(4) or "").strip()
                key = f"{port}/{svc}"
                if key in seen:
                    continue
                seen.add(key)
                rationale = f"porta {port}/{proto} aperta: {svc} {ver}".strip()
                findings.append(
                    Finding(key, "services", "nmap", " ".join(cmd), ref, rationale, "TARGET", time.time())
                )
            for value in validated_flags_from_output(ctx.flags, res.stdout, " ".join(cmd)):
                findings.append(
                    Finding(value, "flag", "nmap", " ".join(cmd), ref,
                            "flag nell'output di nmap (non da nostro input)", "TARGET", time.time())
                )
        return findings
