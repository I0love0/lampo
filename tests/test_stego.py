import asyncio
import math

from PIL import Image

from lampo.units.stego import StegoUnit
from lampo.context import Ctx, Target, TargetKind
from lampo.provenance import Store
from lampo.flags import FlagMatcher
from lampo.config import RunConfig, Level


def _ctx(tmp_path, path, runner, kind="IMAGE"):
    cfg = RunConfig.for_level(Level.SOLVE, outdir=tmp_path, flag_format=r"flag\{[^}]+\}")
    return Ctx(
        Target(str(path), TargetKind.FILE, kind), cfg, Store(tmp_path), runner, None,
        FlagMatcher(r"flag\{[^}]+\}"),
    )


def _png(tmp_path):
    p = tmp_path / "img.png"
    Image.new("RGB", (8, 8), (10, 20, 30)).save(p)
    return p


def test_strings_flag(tmp_path):
    from conftest import FakeRunner

    p = _png(tmp_path)
    runner = FakeRunner({"strings": "junk\nflag{strings}\nmore"})
    fs = asyncio.run(StegoUnit().run(_ctx(tmp_path, p, runner)))
    assert any(f.value == "flag{strings}" for f in fs)


def test_steghide_missing_reports_unavailable(tmp_path):
    from conftest import FakeRunner

    p = _png(tmp_path)
    fs = asyncio.run(StegoUnit().run(_ctx(tmp_path, p, FakeRunner(missing=True))))
    assert any("non disponibile" in f.rationale for f in fs)


def _hide_lsb(path, msg: bytes):
    data = msg + b"\x00"
    bits = [(byte >> (7 - b)) & 1 for byte in data for b in range(8)]
    pixels_needed = math.ceil(len(bits) / 3)
    side = max(2, math.ceil(pixels_needed ** 0.5))
    img = Image.new("RGB", (side, side), (0, 0, 0))
    flat = [c for px in img.getdata() for c in px]
    for i, bit in enumerate(bits):
        flat[i] = (flat[i] & ~1) | bit
    img.putdata([tuple(flat[i:i + 3]) for i in range(0, len(flat), 3)])
    img.save(path)


def test_lsb_real(tmp_path):
    from conftest import FakeRunner

    p = tmp_path / "lsb.png"
    _hide_lsb(p, b"flag{lsb}")
    fs = asyncio.run(StegoUnit().run(_ctx(tmp_path, p, FakeRunner())))
    assert any(f.value == "flag{lsb}" for f in fs)
