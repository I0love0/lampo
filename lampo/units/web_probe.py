"""Unit web: fingerprint (whatweb) -> content discovery (feroxbuster) -> nuclei.

Inietta il contesto di autenticazione (cookie, header custom, basic-auth da
--creds, e path) nei comandi, cosi' le challenge con login restano risolvibili.
Ogni output viene scansionato per flag, ma una stringa tipo-flag che abbiamo
mandato noi (header/payload) e che riaffiora NON viene validata.
"""

from __future__ import annotations

import base64
import re
import time
from urllib.parse import urlparse

from lampo.context import TargetKind
from lampo.flags import validated_flags_from_output
from lampo.provenance import Finding
from lampo.proxy import proxy_args
from lampo.units import BaseUnit, register

_STATUS_RE = re.compile(r"^\s*(\d{3})\b")
_URL_RE = re.compile(r"(https?://\S+)")


@register
class WebProbeUnit(BaseUnit):
    category = "web"
    cost = 3

    def matches(self, ctx) -> int | None:
        if ctx.target.kind is TargetKind.URL or ctx.config.url:
            return 8
        if ctx.target.kind in (TargetKind.IP, TargetKind.HOST):
            return 6
        return None

    def _base_url(self, ctx) -> str:
        if ctx.config.url:
            base = ctx.config.url
        elif ctx.target.kind is TargetKind.URL:
            base = ctx.target.raw
        else:
            port = f":{ctx.config.port}" if ctx.config.port else ""
            base = f"http://{ctx.target.raw}{port}/"
        if ctx.config.path:
            base = base.rstrip("/") + "/" + ctx.config.path.lstrip("/")
        return base

    def _auth_args(self, ctx) -> list[str]:
        """Header custom (--header) + basic-auth (--creds) come argomenti -H."""
        args: list[str] = []
        for h in ctx.config.header or []:
            args += ["-H", h]
        if ctx.config.creds and ":" in ctx.config.creds:
            token = base64.b64encode(ctx.config.creds.encode()).decode()
            args += ["-H", f"Authorization: Basic {token}"]
        return args

    async def run(self, ctx) -> list[Finding]:
        url = self._base_url(ctx)
        cookie = ctx.config.cookie
        auth = self._auth_args(ctx)
        findings: list[Finding] = []

        # 1) fingerprint
        whatweb = ["whatweb", url, *proxy_args("whatweb", ctx.config.proxy)]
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
        wl = ctx.wordlists.get("web_dirs", ctx.config.wl_tier()) if ctx.wordlists else None
        if wl is not None:
            ferox = ["feroxbuster", "-u", url, "-w", str(wl), "--silent", *auth,
                     *proxy_args("feroxbuster", ctx.config.proxy)]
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
                    sm = _STATUS_RE.match(line)
                    status = sm.group(1) if sm else "?"
                    findings.append(
                        Finding(path, "web", "feroxbuster", " ".join(ferox), ref,
                                f"percorso trovato ({status})", "TARGET", time.time())
                    )
                findings += self._flags(ctx, res.stdout, "feroxbuster", ferox, ref)

        # 3) vuln scan
        nuclei = ["nuclei", "-u", url, *auth, *proxy_args("nuclei", ctx.config.proxy)]
        if cookie:
            nuclei += ["-H", f"Cookie: {cookie}"]
        res = await ctx.runner.run(nuclei, timeout=600)
        if not res.missing and res.stdout.strip():
            ref = ctx.store.save_output("nuclei.txt", res.stdout.encode())
            findings += self._flags(ctx, res.stdout, "nuclei", nuclei, ref)

        return findings

    def _flags(self, ctx, text, tool, cmd, ref) -> list[Finding]:
        our_input = " ".join(cmd)
        return [
            Finding(value, "flag", tool, our_input, ref,
                    "flag trovato nell'output (non da nostro input)", "TARGET", time.time())
            for value in validated_flags_from_output(ctx.flags, text, our_input)
        ]
