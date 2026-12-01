"""Unit steganografia: metadati, stringhe, binwalk, steghide, zsteg, e LSB (Pillow).

Ogni artefatto estratto (stringhe, file steghide, byte LSB) passa per l'helper
condiviso `harvest_flags` (catena di decodifica + guard anti-falso-positivo, anche
token-per-token su output multi-riga). Tool mancante → "non disponibile" (META).
"""

from __future__ import annotations

import time

from lampo.context import TargetKind
from lampo.harvest import harvest_flags, unavailable
from lampo.provenance import Finding
from lampo.units import BaseUnit, register


def _lsb_extract(path, max_bytes: int = 8192) -> bytes:
    from PIL import Image

    img = Image.open(path).convert("RGB")
    bits: list[int] = []
    needed_bits = max_bytes * 8
    for px in img.getdata():
        for ch in px:
            bits.append(ch & 1)
        if len(bits) >= needed_bits + 8:
            break
    out = bytearray()
    for i in range(0, len(bits) - 7, 8):
        byte = 0
        for b in range(8):
            byte = (byte << 1) | bits[i + b]
        if byte == 0:
            break
        out.append(byte)
        if len(out) >= max_bytes:
            break
    return bytes(out)


@register
class StegoUnit(BaseUnit):
    category = "stego"
    cost = 2

    def matches(self, ctx) -> int | None:
        if ctx.target.kind is TargetKind.FILE and ctx.target.file_kind in {"IMAGE", "AUDIO"}:
            return 8
        if ctx.target.kind is TargetKind.FILE and ctx.target.file_kind == "UNKNOWN":
            return 5
        return None

    async def run(self, ctx) -> list[Finding]:
        path = ctx.target.path
        findings: list[Finding] = []

        for cmd, label in (
            (["exiftool", str(path)], "exiftool"),
            (["strings", "-n", "6", str(path)], "strings"),
            (["binwalk", str(path)], "binwalk"),
        ):
            res = await ctx.runner.run(cmd, timeout=120)
            if res.missing:
                findings.append(unavailable(cmd, "stego"))
                continue
            findings += harvest_flags(ctx, res.stdout, label, cmd)

        # steghide: passphrase vuota + eventuale --creds
        out_file = ctx.store.loot_dir / "steghide.out"
        passphrases = [""] + ([ctx.config.creds] if ctx.config.creds else [])
        for pw in passphrases:
            cmd = ["steghide", "extract", "-sf", str(path), "-p", pw, "-xf", str(out_file), "-f"]
            res = await ctx.runner.run(cmd, timeout=60)
            if res.missing:
                findings.append(unavailable(cmd, "stego"))
                break
            if out_file.exists():
                data = out_file.read_bytes().decode("latin-1", "replace")
                findings += harvest_flags(ctx, data, "steghide", cmd)
                break

        if ctx.target.file_kind == "IMAGE":
            cmd = ["zsteg", "-a", str(path)]
            res = await ctx.runner.run(cmd, timeout=120)
            if res.missing:
                findings.append(unavailable(cmd, "stego"))
            else:
                findings += harvest_flags(ctx, res.stdout, "zsteg", cmd)

        # LSB in casa (Pillow)
        if ctx.target.file_kind in {"IMAGE", "UNKNOWN"}:
            try:
                data = _lsb_extract(path)
            except Exception:
                data = b""
            if data:
                findings += harvest_flags(
                    ctx, data.decode("latin-1", "replace"), "lsb-pillow", ["lsb-pillow", str(path)]
                )

        return findings
