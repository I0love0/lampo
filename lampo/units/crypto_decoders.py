"""Unit crypto: catena di decoder deterministica, completamente offline.

Sbuccia strato dopo strato (base64/base32/hex/url/rot13) finche' emerge un flag
o non c'e' piu' progresso. Il flag proviene dall'input della challenge: sorgente
TARGET. Nessuna IA, nessuna rete.
"""

from __future__ import annotations

import base64
import binascii
import codecs
import time
import urllib.parse

from lampo.context import TargetKind
from lampo.flags import FlagSource
from lampo.provenance import Finding
from lampo.units import BaseUnit, register

_MAX_DEPTH = 16


def _printable(b: bytes) -> str | None:
    try:
        s = b.decode("utf-8")
    except UnicodeDecodeError:
        return None
    if not s:
        return None
    ok = sum(1 for c in s if c.isprintable() or c in "\n\t\r ")
    return s if ok / len(s) >= 0.9 else None


def _b64(s: str) -> str | None:
    t = "".join(s.split())
    if len(t) < 4:
        return None
    t += "=" * (-len(t) % 4)
    try:
        return _printable(base64.b64decode(t, validate=True))
    except (binascii.Error, ValueError):
        return None


def _b32(s: str) -> str | None:
    t = "".join(s.split()).upper()
    if len(t) < 8:
        return None
    t += "=" * (-len(t) % 8)
    try:
        return _printable(base64.b32decode(t))
    except (binascii.Error, ValueError):
        return None


def _hex(s: str) -> str | None:
    t = "".join(s.split())
    if len(t) < 4 or len(t) % 2 != 0:
        return None
    try:
        return _printable(bytes.fromhex(t))
    except ValueError:
        return None


def _url(s: str) -> str | None:
    if "%" not in s:
        return None
    dec = urllib.parse.unquote(s)
    return dec if dec != s else None


def _rot13(s: str) -> str | None:
    if not any(c.isalpha() for c in s):
        return None
    dec = codecs.encode(s, "rot_13")
    return dec if dec != s else None


# Prima le decodifiche strutturali, poi i cifrari "che funzionano sempre".
DECODERS = [("base64", _b64), ("base32", _b32), ("hex", _hex), ("url", _url), ("rot13", _rot13)]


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
        current = self._input_text(ctx)
        seen = {current}
        chain: list[str] = []
        for _ in range(_MAX_DEPTH):
            for cand in ctx.flags.scan(current, FlagSource.TARGET):
                if cand.validated:
                    desc = " > ".join(chain) if chain else "raw"
                    return [
                        Finding(
                            cand.value, "crypto", "decoder-chain",
                            f"decoder-chain: {desc}", None,
                            "flag emersa dalla catena di decodifica", "TARGET", time.time(),
                        )
                    ]
            nxt = used = None
            for name, fn in DECODERS:
                dec = fn(current)
                if dec and dec != current and dec not in seen:
                    nxt, used = dec, name
                    break
            if nxt is None:
                break
            seen.add(nxt)
            chain.append(used)
            current = nxt
        return []
