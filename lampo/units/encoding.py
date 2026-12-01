"""Unit encoding/misc: decoder extra (base58/base85/morse) + QR/barcode (zbarimg).

Pure-python per base58/base85/morse (nessuna nuova dipendenza); i risultati passano
per la catena condivisa `decode_chain` per sbucciare eventuali strati annidati.
"""

from __future__ import annotations

import base64
import time

from lampo.context import TargetKind
from lampo.decoders import _printable, decode_chain
from lampo.provenance import Finding
from lampo.units import BaseUnit, register

_B58_ALPHABET = "123456789ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz"

_MORSE = {
    ".-": "A", "-...": "B", "-.-.": "C", "-..": "D", ".": "E", "..-.": "F", "--.": "G",
    "....": "H", "..": "I", ".---": "J", "-.-": "K", ".-..": "L", "--": "M", "-.": "N",
    "---": "O", ".--.": "P", "--.-": "Q", ".-.": "R", "...": "S", "-": "T", "..-": "U",
    "...-": "V", ".--": "W", "-..-": "X", "-.--": "Y", "--..": "Z",
    "-----": "0", ".----": "1", "..---": "2", "...--": "3", "....-": "4", ".....": "5",
    "-....": "6", "--...": "7", "---..": "8", "----.": "9",
}


def _b58(s: str) -> str | None:
    t = s.strip()
    if not t or any(c not in _B58_ALPHABET for c in t):
        return None
    num = 0
    for c in t:
        num = num * 58 + _B58_ALPHABET.index(c)
    body = num.to_bytes((num.bit_length() + 7) // 8, "big") if num else b""
    pad = len(t) - len(t.lstrip("1"))
    return _printable(b"\x00" * pad + body)


def _b85(s: str) -> str | None:
    t = "".join(s.split())
    for fn in (base64.b85decode, base64.a85decode):
        try:
            r = _printable(fn(t))
        except Exception:
            r = None
        if r:
            return r
    return None


def _morse(s: str) -> str | None:
    if not s.strip() or set(s.strip()) - set(".- /"):
        return None
    words = s.strip().split(" / ") if " / " in s else [s.strip()]
    out = [" ".join("".join(_MORSE.get(tok, "") for tok in w.split()) for w in [word]) for word in words]
    res = " ".join(out).strip()
    return res or None


@register
class EncodingUnit(BaseUnit):
    category = "encoding"
    cost = 1

    def matches(self, ctx) -> int | None:
        k = ctx.target.kind
        if k is TargetKind.FILE and ctx.target.file_kind == "IMAGE":
            return 8
        if k is TargetKind.BLOB:
            return 7
        if k is TargetKind.FILE and ctx.target.file_kind in {"UNKNOWN", "B64"}:
            return 6
        return None

    def _input_text(self, ctx) -> str:
        if ctx.target.kind is TargetKind.FILE and ctx.target.path is not None:
            return ctx.target.path.read_text(errors="replace")
        return ctx.target.raw

    async def run(self, ctx) -> list[Finding]:
        if ctx.target.kind is TargetKind.FILE and ctx.target.file_kind == "IMAGE":
            return await self._qr(ctx)

        text = self._input_text(ctx)
        candidates: list[tuple[str, str]] = [("raw", text)]
        for name, fn in (("base58", _b58), ("base85", _b85), ("morse", _morse)):
            decoded = fn(text)
            if decoded:
                candidates.append((name, decoded))

        for name, decoded in candidates:
            flag, chain = decode_chain(decoded, ctx.flags)
            if flag:
                via = name if not chain else f"{name} > " + " > ".join(chain)
                return [
                    Finding(flag, "encoding", "encoding-chain", f"encoding: {via}", None,
                            "flag decodificata", "TARGET", time.time())
                ]
        return []

    async def _qr(self, ctx) -> list[Finding]:
        path = ctx.target.path
        cmd = ["zbarimg", "-q", "--raw", str(path)]
        res = await ctx.runner.run(cmd, timeout=60)
        if res.missing:
            return [
                Finding(f"zbarimg/{path.name}", "encoding", "zbarimg", " ".join(cmd), None,
                        "zbarimg non disponibile", "META", time.time())
            ]
        flag, _chain = decode_chain(res.stdout, ctx.flags)
        if flag:
            return [
                Finding(flag, "encoding", "zbarimg", " ".join(cmd), None,
                        "flag da QR/barcode", "TARGET", time.time())
            ]
        return []
