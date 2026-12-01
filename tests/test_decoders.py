import base64

from lampo.decoders import decode_chain
from lampo.flags import FlagMatcher


def _double_b64(s: str) -> str:
    return base64.b64encode(base64.b64encode(s.encode())).decode()


def test_decode_chain_finds_flag():
    flag, chain = decode_chain(_double_b64("flag{x}"), FlagMatcher(r"flag\{[^}]+\}"))
    assert flag == "flag{x}"
    assert chain  # la catena non e' vuota


def test_decode_chain_no_flag():
    flag, chain = decode_chain("just some text", FlagMatcher(r"flag\{[^}]+\}"))
    assert flag is None
