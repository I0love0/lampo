import asyncio

from lampo.units.encoding import EncodingUnit, _b58, _morse
from lampo.context import Ctx, Target, TargetKind
from lampo.provenance import Store
from lampo.flags import FlagMatcher
from lampo.config import RunConfig, Level


def _b58encode(data: bytes) -> str:
    alpha = "123456789ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz"
    num = int.from_bytes(data, "big")
    s = ""
    while num:
        num, r = divmod(num, 58)
        s = alpha[r] + s
    return "1" * (len(data) - len(data.lstrip(b"\x00"))) + s


def _ctx_blob(tmp_path, raw):
    cfg = RunConfig.for_level(Level.SOLVE, outdir=tmp_path, flag_format=r"flag\{[^}]+\}")
    return Ctx(Target(raw, TargetKind.BLOB), cfg, Store(tmp_path), None, None, FlagMatcher(r"flag\{[^}]+\}"))


def test_base58_flag(tmp_path):
    enc = _b58encode(b"flag{b58}")
    fs = asyncio.run(EncodingUnit().run(_ctx_blob(tmp_path, enc)))
    assert any(f.value == "flag{b58}" for f in fs)


def test_morse_decodes():
    assert _morse(".... .").strip() == "HE"


def test_qr_via_zbarimg(tmp_path):
    from conftest import FakeRunner

    img = tmp_path / "q.png"
    img.write_bytes(b"\x89PNG\r\n\x1a\n" + b"\x00" * 20)
    cfg = RunConfig.for_level(Level.SOLVE, outdir=tmp_path, flag_format=r"flag\{[^}]+\}")
    ctx = Ctx(
        Target(str(img), TargetKind.FILE, "IMAGE"), cfg, Store(tmp_path),
        FakeRunner({"zbarimg": "flag{qr}\n"}), None, FlagMatcher(r"flag\{[^}]+\}"),
    )
    fs = asyncio.run(EncodingUnit().run(ctx))
    assert any(f.value == "flag{qr}" for f in fs)
