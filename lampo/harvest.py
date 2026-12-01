"""Helper condiviso dalle unit per tradurre l'output di un tool in Finding:
flag diretti (con guard anti-falso-positivo) o emersi dalla catena di decodifica,
e il finding "non disponibile" per un tool assente.
"""

from __future__ import annotations

import time

from lampo.decoders import decode_chain
from lampo.flags import validated_flags_from_output
from lampo.provenance import Finding


def unavailable(cmd, category: str) -> Finding:
    return Finding(
        cmd[0], category, cmd[0], " ".join(cmd), None,
        f"{cmd[0]} non disponibile", "META", time.time(),
    )


def harvest_flags(ctx, text: str, tool: str, cmd) -> list[Finding]:
    cmd_str = " ".join(cmd)
    out: list[Finding] = []
    for value in validated_flags_from_output(ctx.flags, text, cmd_str):
        out.append(Finding(value, "flag", tool, cmd_str, None, "flag nell'output", "TARGET", time.time()))
    if not out:
        flag, chain = decode_chain(text, ctx.flags)
        if flag and flag not in cmd_str:
            via = " > ".join(chain) if chain else "diretto"
            out.append(Finding(flag, "flag", tool, cmd_str, None, f"flag decodificata ({via})", "TARGET", time.time()))
    return out
