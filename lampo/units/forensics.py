"""Unit forensics: carving (binwalk/foremost) ed estrazione pcap (tshark).

Segnala elementi annidati e cerca flag negli output e nei file carvati.
Tool mancante → "non disponibile" (META), nessun crash.
"""

from __future__ import annotations

import re
import time

from lampo.context import TargetKind
from lampo.harvest import harvest_flags, unavailable
from lampo.provenance import Finding
from lampo.units import BaseUnit, register

# "120    0x78    Zip archive data, name: secret"
_BINWALK_RE = re.compile(r"^\s*\d+\s+0x[0-9A-Fa-f]+\s+(.+)$")


@register
class ForensicsUnit(BaseUnit):
    category = "forensics"
    cost = 3

    def matches(self, ctx) -> int | None:
        if ctx.target.kind is TargetKind.FILE and ctx.target.file_kind in {"ARCHIVE", "PCAP", "UNKNOWN"}:
            return 6
        return None

    async def run(self, ctx) -> list[Finding]:
        path = ctx.target.path
        findings: list[Finding] = []

        if ctx.target.file_kind == "PCAP":
            cmd = ["tshark", "-r", str(path)]
            res = await ctx.runner.run(cmd, timeout=120)
            if res.missing:
                findings.append(unavailable(cmd, "forensics"))
            else:
                findings += harvest_flags(ctx, res.stdout, "tshark", cmd)

        cmd = ["binwalk", str(path)]
        res = await ctx.runner.run(cmd, timeout=120)
        if res.missing:
            findings.append(unavailable(cmd, "forensics"))
        else:
            for line in res.stdout.splitlines():
                m = _BINWALK_RE.match(line)
                if m:
                    findings.append(
                        Finding(m.group(1).strip()[:120], "forensics", "binwalk", " ".join(cmd), None,
                                "elemento annidato rilevato", "TARGET", time.time())
                    )
            findings += harvest_flags(ctx, res.stdout, "binwalk", cmd)

        out_dir = ctx.store.loot_dir / "foremost"
        cmd = ["foremost", "-i", str(path), "-o", str(out_dir), "-T"]
        res = await ctx.runner.run(cmd, timeout=120)
        if res.missing:
            findings.append(unavailable(cmd, "forensics"))
        elif out_dir.exists():
            for f in out_dir.rglob("*"):
                if f.is_file():
                    try:
                        data = f.read_bytes()[:8192].decode("latin-1", "replace")
                    except OSError:
                        continue
                    findings += harvest_flags(ctx, data, "foremost", cmd)

        return findings
