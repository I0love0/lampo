"""Unit crypto: catena di decoder deterministica, completamente offline.

La logica della catena vive in `lampo.decoders` (condivisa con le altre unit);
qui la unit la applica all'input della challenge (sorgente TARGET).
"""

from __future__ import annotations

import time

from lampo.context import TargetKind
from lampo.decoders import decode_chain
from lampo.provenance import Finding
from lampo.units import BaseUnit, register


@register
class DecoderChainUnit(BaseUnit):
    category = "crypto"
    cost = 1

    def matches(self, ctx) -> int | None:
        kind = ctx.target.kind
        if kind is TargetKind.BLOB:
            return 8
        if kind is TargetKind.FILE and ctx.target.file_kind in {"B64", "HASH", "UNKNOWN"}:
            return 7
        return None

    def _input_text(self, ctx) -> str:
        if ctx.target.kind is TargetKind.FILE and ctx.target.path is not None:
            return ctx.target.path.read_text(errors="replace")
        return ctx.target.raw

    async def run(self, ctx) -> list[Finding]:
        flag, chain = decode_chain(self._input_text(ctx), ctx.flags)
        if flag is None:
            return []
        desc = " > ".join(chain) if chain else "raw"
        return [
            Finding(flag, "crypto", "decoder-chain", f"decoder-chain: {desc}", None,
                    "flag emersa dalla catena di decodifica", "TARGET", time.time())
        ]
