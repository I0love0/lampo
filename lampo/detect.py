"""Riconoscimento del bersaglio: IP / host / URL / file / blob inline."""

from __future__ import annotations

import ipaddress
import re
from pathlib import Path

from lampo.context import Target, TargetKind

_HOST_RE = re.compile(r"^(?=.{1,253}$)([a-zA-Z0-9](-?[a-zA-Z0-9])*\.)+[a-zA-Z]{2,}$")
_HEX_RE = re.compile(r"^[0-9a-fA-F]+$")
_B64_RE = re.compile(r"^[A-Za-z0-9+/=\s]+$")
_HASH_LENS = {32, 40, 56, 64, 96, 128}


def detect_target(raw: str) -> Target:
    s = raw.strip()
    try:
        is_file = Path(raw).is_file()
    except OSError:
        is_file = False
    if is_file:
        return Target(raw, TargetKind.FILE, detect_file_kind(Path(raw)))
    if s.startswith(("http://", "https://")):
        return Target(raw, TargetKind.URL)
    try:
        ipaddress.ip_address(s)
        return Target(raw, TargetKind.IP)
    except ValueError:
        pass
    if _HOST_RE.match(s):
        return Target(raw, TargetKind.HOST)
    return Target(raw, TargetKind.BLOB)


def detect_file_kind(path: Path | str) -> str:
    data = Path(path).read_bytes()[:4096]
    if b"-----BEGIN" in data:
        return "PEM"
    if data[:2] == b"PK" or data[:2] == b"\x1f\x8b" or data[:4] == b"Rar!":
        return "ARCHIVE"
    if (
        data[:8] == b"\x89PNG\r\n\x1a\n"
        or data[:3] == b"\xff\xd8\xff"
        or data[:6] in (b"GIF87a", b"GIF89a")
        or data[:2] == b"BM"
    ):
        return "IMAGE"
    if data[:4] == b"RIFF" and data[8:12] == b"WAVE":
        return "AUDIO"
    if data[:4] in (b"\xd4\xc3\xb2\xa1", b"\xa1\xb2\xc3\xd4", b"\x0a\x0d\x0d\x0a"):
        return "PCAP"
    if data[:4] == b"\x7fELF":
        return "ELF"
    if data[:2] == b"MZ":
        return "PE"
    try:
        text = data.decode("utf-8").strip()
    except UnicodeDecodeError:
        return "UNKNOWN"
    if text and _HEX_RE.match(text) and len(text) in _HASH_LENS:
        return "HASH"
    if text and len(text) > 8 and _B64_RE.match(text):
        return "B64"
    return "UNKNOWN"
