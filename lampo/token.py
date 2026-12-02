"""Codec puro per i token di sessione nei cookie.

Decodifica un valore di cookie attraverso una catena (url-decode → base64 → JSON),
riconosce i JWT (firmati) e permette di mutare un campo e **rigenerare** il valore
invertendo la stessa catena. Nessuna IA, nessun I/O: solo trasformazioni pure, così
l'attacco ai cookie (tampering/SQLi) è deterministico e testabile.
"""

from __future__ import annotations

import base64
import json
import re
from dataclasses import dataclass
from typing import Any
from urllib.parse import quote, unquote

# base64url senza padding, 3 segmenti separati da punto (header.payload.signature)
_JWT_RE = re.compile(r"^[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+\.[A-Za-z0-9_-]*$")


@dataclass
class Token:
    """Token decodificato da un cookie.

    `obj`    : la struttura decodificata (tipicamente un dict).
    `chain`  : le trasformazioni applicate in decodifica, dall'esterno all'interno
               (es. ["url", "b64"]); `encode_token` le inverte.
    `signed` : True per i JWT (firmati) — vanno segnalati ma NON attaccati.
    """

    obj: Any
    chain: list[str]
    signed: bool = False


def _b64decode(s: str) -> bytes | None:
    padded = s + "=" * (-len(s) % 4)
    for dec in (base64.b64decode, base64.urlsafe_b64decode):
        try:
            return dec(padded, validate=True)
        except Exception:
            continue
    return None


def _as_struct(raw: Any) -> Any | None:
    try:
        v = json.loads(raw)
    except Exception:
        return None
    return v if isinstance(v, (dict, list)) else None


def decode_token(value: str | None) -> Token | None:
    """Decodifica un valore di cookie a `Token`, o None se non è un token strutturato."""
    if not value:
        return None
    s = value.strip()
    chain: list[str] = []

    if "%" in s:
        u = unquote(s)
        if u != s:
            s = u
            chain.append("url")

    direct = _as_struct(s)
    if direct is not None:
        return Token(direct, chain, signed=False)

    if _JWT_RE.match(s):
        raw = _b64decode(s.split(".")[1])
        if raw is not None:
            payload = _as_struct(raw)
            if payload is not None:
                return Token(payload, chain + ["jwt"], signed=True)

    raw = _b64decode(s)
    if raw is not None:
        v = _as_struct(raw)
        if v is not None:
            return Token(v, chain + ["b64"], signed=False)

    return None


def encode_token(tok: Token) -> str:
    """Rigenera il valore del cookie dopo una mutazione, invertendo `tok.chain`.

    Usa separatori compatti (`{"ID":1}`) come fanno tipicamente i server.
    """
    s = json.dumps(tok.obj, separators=(",", ":"))
    for step in reversed(tok.chain):
        if step == "b64":
            s = base64.b64encode(s.encode()).decode()
        elif step == "url":
            s = quote(s, safe="")
        elif step == "jwt":
            # I token firmati non sono ri-firmabili: non vengono mutati/attaccati,
            # quindi questo ramo non è sul percorso d'attacco.
            s = base64.urlsafe_b64encode(s.encode()).decode().rstrip("=")
    return s


def int_fields(obj: Any) -> list[str]:
    """Chiavi top-level con valore intero (esclusi i bool), bersaglio di tampering/SQLi."""
    if not isinstance(obj, dict):
        return []
    return [k for k, v in obj.items() if isinstance(v, int) and not isinstance(v, bool)]


def set_field(tok: Token, key: str, value: Any) -> Token:
    """Ritorna un nuovo Token con `key` impostato a `value` (per ri-codificare)."""
    obj = dict(tok.obj) if isinstance(tok.obj, dict) else tok.obj
    obj[key] = value
    return Token(obj, list(tok.chain), tok.signed)
