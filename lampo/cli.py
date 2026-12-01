"""Entry point CLI: `lampo <bersaglio> [opzioni]`.

Costruisce config + ctx, scopre le unit, lancia il motore, scrive il report e
stampa il flag. Exit 0 con flag, 2 senza. Nessun output generato da IA.
"""

from __future__ import annotations

import argparse
import asyncio
import re
import sys
from pathlib import Path

from lampo import assist
from lampo.config import DEFAULT_FLAG_RE, Level, RunConfig
from lampo.context import Ctx
from lampo.detect import detect_target
from lampo.flags import FlagMatcher
from lampo.provenance import Store
from lampo.report import Reporter
from lampo.runner import ToolRunner
from lampo.scheduler import Engine
from lampo.submit import submit_flag
from lampo.units import discover
from lampo.wordlists import WordlistIndex


def _safe(s: str) -> str:
    return re.sub(r"[^A-Za-z0-9._-]", "_", s)[:60] or "target"


def _parse(argv):
    p = argparse.ArgumentParser(prog="lampo", description="Risolutore CTF deterministico (web/crypto/servizi)")
    p.add_argument("target", help="IP, host, URL, file o blob")
    p.add_argument("--level", choices=[lv.value for lv in Level], default=Level.SOLVE.value)
    p.add_argument("--tier", choices=["small", "medium", "large"], default=None,
                   help="scaglione wordlist (default: dal livello)")
    p.add_argument("--max-time", type=int, default=None, help="deadline in secondi (report anytime)")
    p.add_argument("--flag-format", default=DEFAULT_FLAG_RE)
    p.add_argument("--cookie", default=None)
    p.add_argument("--header", action="append", default=[])
    p.add_argument("--creds", default=None)
    p.add_argument("--port", type=int, default=None)
    p.add_argument("--path", default=None)
    p.add_argument("--url", default=None)
    p.add_argument("-o", "--outdir", default=None)
    p.add_argument("--wordlist-dir", action="append", default=[], metavar="DIR",
                   help="cartella wordlist aggiuntiva (ripetibile)")
    p.add_argument("--proxy", default=None,
                   help="instrada i tool HTTP via proxy (es. Burp 127.0.0.1:8080)")
    # auto-submit (opt-in): serve almeno --platform + --submit-url
    p.add_argument("--platform", choices=["ctfd", "rctf"], default=None)
    p.add_argument("--submit-url", default=None)
    p.add_argument("--challenge-id", default=None)
    p.add_argument("--submit-token", default=None)
    return p.parse_args(argv)


def main(argv=None) -> int:
    ns = _parse(argv)
    target = detect_target(ns.target)
    outdir = Path(ns.outdir) if ns.outdir else Path("reports") / _safe(ns.target)

    cfg = RunConfig.for_level(
        Level(ns.level),
        outdir=outdir,
        tier=ns.tier,
        max_time=ns.max_time,
        flag_format=ns.flag_format,
        cookie=ns.cookie,
        header=ns.header,
        creds=ns.creds,
        port=ns.port,
        path=ns.path,
        url=ns.url,
        proxy=ns.proxy,
        platform=ns.platform,
        submit_url=ns.submit_url,
        challenge_id=ns.challenge_id,
        submit_token=ns.submit_token,
    )
    store = Store(outdir)
    reporter = Reporter()
    ctx = Ctx(
        target, cfg, store, ToolRunner(cache={}, emit=reporter.render_event),
        WordlistIndex.from_config(extra_dirs=ns.wordlist_dir), FlagMatcher(cfg.flag_format),
    )

    registry = discover()
    result = asyncio.run(Engine(registry, cfg, emit=reporter.render_event).run(ctx))

    assist.rank(store.all())  # seam muto, no-op di default
    reporter.write(store, result, outdir)

    if result.flag:
        print(result.flag)
        if cfg.platform:
            res = submit_flag(cfg, result.flag)
            print(f"submit: {res.status} {res.detail}".rstrip())
        return 0
    print("flag: non disponibile")
    return 2


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main(sys.argv[1:]))
