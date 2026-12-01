import base64

from lampo.harvest import harvest_flags
from lampo.flags import FlagMatcher


class _Ctx:
    def __init__(self, fm):
        self.flags = fm


def test_harvest_decodes_flag_buried_in_multiline():
    b64 = base64.b64encode(b"flag{nested}").decode()
    text = f"junk line\n{b64}\nanother line of noise"
    ctx = _Ctx(FlagMatcher(r"flag\{[^}]+\}"))
    fs = harvest_flags(ctx, text, "strings", ["strings", "-n", "6", "/x"])
    assert any(f.value == "flag{nested}" for f in fs)


def test_harvest_ignores_flag_echoed_from_our_input():
    ctx = _Ctx(FlagMatcher(r"flag\{[^}]+\}"))
    fs = harvest_flags(ctx, "reflected flag{inj}", "nuclei", ["nuclei", "-H", "X: flag{inj}"])
    assert fs == []
