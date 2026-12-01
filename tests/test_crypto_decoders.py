import asyncio
import base64

from lampo.units.crypto_decoders import DecoderChainUnit
from lampo.context import Ctx, Target, TargetKind
from lampo.provenance import Store
from lampo.flags import FlagMatcher
from lampo.config import RunConfig, Level


def _ctx_blob(tmp_path, raw):
    cfg = RunConfig.for_level(Level.SOLVE, outdir=tmp_path, flag_format=r"flag\{[^}]+\}")
    return Ctx(
        Target(raw, TargetKind.BLOB), cfg, Store(tmp_path), None, None,
        FlagMatcher(r"flag\{[^}]+\}"),
    )


def test_double_base64_flag(tmp_path):
    inner = base64.b64encode(b"flag{abc}")
    outer = base64.b64encode(inner).decode()
    fs = asyncio.run(DecoderChainUnit().run(_ctx_blob(tmp_path, outer)))
    assert any(f.value == "flag{abc}" and f.source == "TARGET" for f in fs)


def test_matches_blob(tmp_path):
    assert DecoderChainUnit().matches(_ctx_blob(tmp_path, "whatever")) is not None


def test_no_flag_returns_empty(tmp_path):
    fs = asyncio.run(DecoderChainUnit().run(_ctx_blob(tmp_path, "just some text")))
    assert fs == []
