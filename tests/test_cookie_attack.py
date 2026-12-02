import asyncio

from conftest import FakeRunner
from lampo.config import Level, RunConfig
from lampo.context import Ctx, Target, TargetKind
from lampo.flags import FlagMatcher
from lampo.provenance import Store
from lampo.units.cookie_attack import CookieAttackUnit
from lampo.wordlists import WordlistIndex

FLAG_RE = r"flag\{[^}]+\}"

LANDING = """
<form action="login.php" method="post">
  <input type="text" name="username">
  <input type="password" name="password">
  <button name="login">Login</button>
</form>
<a href="register.php">Sign Up</a>
"""

REGISTER_RESP = "HTTP/1.1 200 OK\r\n\r\n<h4>Registrazione eseguita con successo</h4>"

LOGIN_RESP = (
    "HTTP/1.1 302 Found\r\n"
    "Set-Cookie: login=eyJJRCI6NzN9; Max-Age=3600\r\n"
    "Location: home.php\r\n\r\n"
)


def _ctx(tmp_path, runner, level=Level.SOLVE, url="http://h/", cookie=None):
    cfg = RunConfig.for_level(level, outdir=tmp_path, flag_format=FLAG_RE, url=url, cookie=cookie)
    return Ctx(
        Target(url, TargetKind.URL), cfg, Store(tmp_path), runner,
        WordlistIndex.discover([tmp_path]), FlagMatcher(FLAG_RE),
    )


def test_matches_none_at_safe(tmp_path):
    assert CookieAttackUnit().matches(_ctx(tmp_path, FakeRunner(), level=Level.SAFE)) is None


def test_matches_at_solve(tmp_path):
    assert CookieAttackUnit().matches(_ctx(tmp_path, FakeRunner())) is not None


def test_auto_register_then_flags_unsigned_cookie(tmp_path):
    runner = FakeRunner(
        outputs={"curl": LANDING},
        match={"register.php": REGISTER_RESP, "login.php": LOGIN_RESP},
    )
    findings = asyncio.run(CookieAttackUnit().run(_ctx(tmp_path, runner)))
    reg_calls = [c for c in runner.calls if any("register.php" in str(x) for x in c)]
    assert len(reg_calls) == 1  # UNA sola registrazione usa-e-getta
    assert any("non firmato" in f.value for f in findings)


def test_no_register_and_no_cookie_returns_empty(tmp_path):
    only_login = '<form action="login.php" method="post"><input type="password" name="password"></form>'
    runner = FakeRunner(outputs={"curl": only_login})
    assert asyncio.run(CookieAttackUnit().run(_ctx(tmp_path, runner))) == []


def test_provided_cookie_skips_registration(tmp_path):
    runner = FakeRunner()
    ctx = _ctx(tmp_path, runner, cookie="login=eyJJRCI6NzN9")
    findings = asyncio.run(CookieAttackUnit().run(ctx))
    assert not any("register" in str(c) for c in runner.calls)
    assert any("non firmato" in f.value for f in findings)


def test_curl_missing_no_crash(tmp_path):
    runner = FakeRunner(missing=True)
    assert asyncio.run(CookieAttackUnit().run(_ctx(tmp_path, runner))) == []
