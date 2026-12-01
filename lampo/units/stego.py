"""Unit steganografia: metadati, stringhe, binwalk, steghide, zsteg, e LSB (Pillow).

Ogni artefatto estratto (stringhe, file steghide, byte LSB) passa per la catena
condivisa `decode_chain` e per il guard anti-falso-positivo. Tool mancante →
finding "non disponibile" (META), nessun crash.
"""

from __future__ import annotations

import time

from lampo.context import TargetKind
from lampo.decoders import decode_chain
from lampo.flags import validated_flags_from_output
from lampo.provenance import Finding
from lampo.units import BaseUnit, register


def _lsb_extract(path, max_bytes: int = 8192) -> bytes:
    from PIL import Image

    img = Image.open(path).convert("RGB")
    bits: list[int] = []
    for px in img.getdata():
        for ch in px:
            bits.append(ch & 1)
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

    def _unavailable(self, cmd) -> Finding:
        return Finding(
            cmd[0], "stego", cmd[0], " ".join(cmd), None,
            f"{cmd[0]} non disponibile", "META", time.time(),
        )

    def _harvest(self, ctx, text, tool, cmd) -> list[Finding]:
        """Flag diretti (con guard) o emersi dalla catena di decodifica."""
        cmd_str = " ".join(cmd)
        out: list[Finding] = []
        for value in validated_flags_from_output(ctx.flags, text, cmd_str):
            out.append(Finding(value, "flag", tool, cmd_str, None, "flag nell'output stego", "TARGET", time.time()))
        if not out:
            flag, chain = decode_chain(text, ctx.flags)
            if flag and flag not in cmd_str:
                via = " > ".join(chain) if chain else "diretto"
                out.append(Finding(flag, "flag", tool, cmd_str, None, f"flag da artefatto stego ({via})", "TARGET", time.time()))
        return out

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
                findings.append(self._unavailable(cmd))
                continue
            findings += self._harvest(ctx, res.stdout, label, cmd)

        # steghide: passphrase vuota + eventuale --creds
        out_file = ctx.store.loot_dir / "steghide.out"
        passphrases = [""] + ([ctx.config.creds] if ctx.config.creds else [])
        for pw in passphrases:
            cmd = ["steghide", "extract", "-sf", str(path), "-p", pw, "-xf", str(out_file), "-f"]
            res = await ctx.runner.run(cmd, timeout=60)
            if res.missing:
                findings.append(self._unavailable(cmd))
                break
            if out_file.exists():
                data = out_file.read_bytes().decode("latin-1", "replace")
                findings += self._harvest(ctx, data, "steghide", cmd)
                break

        # zsteg (PNG/BMP)
        if ctx.target.file_kind == "IMAGE":
            cmd = ["zsteg", "-a", str(path)]
            res = await ctx.runner.run(cmd, timeout=120)
            if res.missing:
                findings.append(self._unavailable(cmd))
            else:
                findings += self._harvest(ctx, res.stdout, "zsteg", cmd)

        # LSB in casa (Pillow)
        if ctx.target.file_kind in {"IMAGE", "UNKNOWN"}:
            try:
                data = _lsb_extract(path)
            except Exception:
                data = b""
            if data:
                findings += self._harvest(ctx, data.decode("latin-1", "replace"), "lsb-pillow", ["lsb-pillow", str(path)])

        return findings
