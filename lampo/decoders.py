"""Catena di decoder deterministica, condivisa da crypto/encoding/stego/forensics.

Sbuccia strato dopo strato (base64/base32/hex/url/rot13) finche' emerge un flag
validato o non c'e' piu' progresso. Niente IA, niente rete.
"""

from __future__ import annotations

import base64
import binascii
import codecs
import urllib.parse

from lampo.flags import FlagSource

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


def decode_chain(text: str, flag_matcher, max_depth: int = _MAX_DEPTH) -> tuple[str | None, list[str]]:
    """Ritorna (flag_validato|None, catena_di_decoder_usati)."""
    current = text
    seen = {current}
    chain: list[str] = []
    for _ in range(max_depth):
        for cand in flag_matcher.scan(current, FlagSource.TARGET):
            if cand.validated:
                return cand.value, chain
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
    return None, chain
