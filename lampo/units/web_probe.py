"""Unit web: fingerprint (whatweb) -> content discovery (feroxbuster) -> nuclei.

Inietta il contesto di autenticazione (cookie/header) nei comandi, cosi' le
challenge con login restano risolvibili. Ogni output viene scansionato per flag
(sorgente TARGET).
"""

from __future__ import annotations

import re
import time
from urllib.parse import urlparse

from lampo.context import TargetKind
from lampo.flags import FlagSource
from lampo.provenance import Finding
from lampo.units import BaseUnit, register

_STATUS_RE = re.compile(r"^\s*(\d{3})\b")
_URL_RE = re.compile(r"(https?://\S+)")


@register
class WebProbeUnit(BaseUnit):
    category = "web"
    cost = 2

    def matches(self, ctx) -> int | None:
        if ctx.target.kind is TargetKind.URL or ctx.config.url:
            return 8
        if ctx.target.kind in (TargetKind.IP, TargetKind.HOST):
            return 6
        return None

    def _base_url(self, ctx) -> str:
        if ctx.config.url:
            return ctx.config.url
        if ctx.target.kind is TargetKind.URL:
            return ctx.target.raw
        scheme = "http"
        host = ctx.target.raw
        port = f":{ctx.config.port}" if ctx.config.port else ""
        return f"{scheme}://{host}{port}/"

    async def run(self, ctx) -> list[Finding]:
        url = self._base_url(ctx)
        findings: list[Finding] = []
        cookie = ctx.config.cookie

        # 1) fingerprint
        whatweb = ["whatweb", url]
        if cookie:
            whatweb += ["--cookie", cookie]
        res = await ctx.runner.run(whatweb, timeout=120)
        if not res.missing and res.stdout.strip():
            ref = ctx.store.save_output("whatweb.txt", res.stdout.encode())
            findings.append(
                Finding(url, "web", "whatweb", " ".join(whatweb), ref,
                        res.stdout.strip().splitlines()[0][:200], "TARGET", time.time())
            )
            findings += self._flags(ctx, res.stdout, "whatweb", whatweb, ref)

        # 2) content discovery
        wl = ctx.wordlists.get("web_dirs", "small") if ctx.wordlists else None
        if wl is not None:
            ferox = ["feroxbuster", "-u", url, "-w", str(wl), "--silent"]
            if cookie:
                ferox += ["-b", cookie]
            res = await ctx.runner.run(ferox, timeout=600)
            if not res.missing:
                ref = ctx.store.save_output("feroxbuster.txt", res.stdout.encode())
                for line in res.stdout.splitlines():
                    m = _URL_RE.search(line)
                    if not m:
                        continue
                    path = urlparse(m.group(1)).path or "/"
                    status = (_STATUS_RE.match(line) or [None, "?"])[1] if _STATUS_RE.match(line) else "?"
                    findings.append(
                        Finding(path, "web", "feroxbuster", " ".join(ferox), ref,
                                f"percorso trovato ({status})", "TARGET", time.time())
                    )
                findings += self._flags(ctx, res.stdout, "feroxbuster", ferox, ref)

        # 3) vuln scan
        nuclei = ["nuclei", "-u", url]
        if cookie:
            nuclei += ["-H", f"Cookie: {cookie}"]
        res = await ctx.runner.run(nuclei, timeout=600)
        if not res.missing and res.stdout.strip():
            ref = ctx.store.save_output("nuclei.txt", res.stdout.encode())
            findings += self._flags(ctx, res.stdout, "nuclei", nuclei, ref)

        return findings

    def _flags(self, ctx, text, tool, cmd, ref) -> list[Finding]:
        out = []
        for cand in ctx.flags.scan(text, FlagSource.TARGET):
            if cand.validated:
                out.append(
                    Finding(cand.value, "flag", tool, " ".join(cmd), ref,
                            "flag trovato nell'output", "TARGET", time.time())
                )
        return out
