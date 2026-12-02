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


def _ctx(tmp_path, runner, level=Level.SOLVE, url="http://h/", cookie=None, path=None):
    cfg = RunConfig.for_level(level, outdir=tmp_path, flag_format=FLAG_RE, url=url, cookie=cookie, path=path)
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


# --- Task 3: tampering ID (BOLA) -------------------------------------------

HOME_BENIGN = "<h1>Welcome someone!</h1>"
HOME_ADMIN_FLAG = "<h1>Welcome admin!</h1> flag{b0la_1mp3rs0n4t10n}"


def _jwt(payload):
    import base64
    import json

    def b(d):
        return base64.urlsafe_b64encode(json.dumps(d).encode()).decode().rstrip("=")

    return b({"alg": "HS256"}) + "." + b(payload) + ".sig"


def test_tampering_finds_flag_via_other_user_id(tmp_path):
    # Con l'ID forgiato a 1 (eyJJRCI6MX0=) l'endpoint riflette la pagina admin col flag.
    runner = FakeRunner(outputs={"curl": HOME_BENIGN}, match={"eyJJRCI6MX0": HOME_ADMIN_FLAG})
    ctx = _ctx(tmp_path, runner, cookie="login=eyJJRCI6NzN9")
    findings = asyncio.run(CookieAttackUnit().run(ctx))
    assert any(f.category == "flag" and "flag{b0la_1mp3rs0n4t10n}" in f.value for f in findings)


def test_tampering_no_flag_when_responses_uniform(tmp_path):
    runner = FakeRunner(outputs={"curl": HOME_BENIGN})
    ctx = _ctx(tmp_path, runner, cookie="login=eyJJRCI6NzN9")
    findings = asyncio.run(CookieAttackUnit().run(ctx))
    assert not any(f.category == "flag" for f in findings)


def test_signed_token_is_not_attacked(tmp_path):
    runner = FakeRunner(outputs={"curl": HOME_BENIGN})
    ctx = _ctx(tmp_path, runner, cookie=f"login={_jwt({'ID': 1})}")
    findings = asyncio.run(CookieAttackUnit().run(ctx))
    assert not any(f.category == "flag" for f in findings)
    assert not any("--cookie" in str(c) for c in runner.calls)  # nessuna richiesta d'attacco
    assert any("firmato" in f.value for f in findings)


# --- Task 4: SQLi nel cookie ----------------------------------------------

def test_sqli_in_cookie_extracts_flag(tmp_path):
    # Cookie JSON in chiaro così i payload iniettati sono leggibili nel comando.
    PRE, POST = "zzLAMPzz", "zzPMALzz"
    runner = FakeRunner(
        outputs={"curl": "<h1>Welcome 73!</h1>"},  # baseline + tamper: nessun flag
        match={
            "group_concat(flag)": "<h1>Welcome flag{c00ki3_sqli_pwn}!</h1>",
            "table_name='here_is_the_flag'": f"<h1>Welcome {PRE}flag{POST}!</h1>",
            "group_concat(table_name)": f"<h1>Welcome {PRE}here_is_the_flag,users{POST}!</h1>",
            "l4mpomark3r": "<h1>Welcome l4mpomark3r!</h1>",
            "AND 1=1": "<h1>Welcome 73!</h1>",
            "AND 1=2": "<h1>Welcome !</h1>",
        },
    )
    ctx = _ctx(tmp_path, runner, cookie='login={"ID":73}')
    findings = asyncio.run(CookieAttackUnit().run(ctx))
    assert any(f.category == "flag" and "flag{c00ki3_sqli_pwn}" in f.value for f in findings)


# --- Task 5: integrazione end-to-end --------------------------------------

def test_end_to_end_auto_register_to_flag(tmp_path):
    # Catena completa: landing (login+register) → register (una volta) → login 302
    # con cookie base64 {"ID":73} → home.php; forgiando ID=1 (eyJJRCI6MX0=) esce il flag.
    home_admin = "<h1>Welcome admin!</h1> flag{end2end_c00kie}"
    runner = FakeRunner(
        outputs={"curl": LANDING},
        match={
            "register.php": REGISTER_RESP,
            "login.php": LOGIN_RESP,          # Set-Cookie: login=eyJJRCI6NzN9 / Location: home.php
            "eyJJRCI6MX0": home_admin,         # home.php con ID=1 forgiato → flag
            "home.php": "<h1>Welcome someone!</h1>",  # home.php con altri ID → benigno
        },
    )
    findings = asyncio.run(CookieAttackUnit().run(_ctx(tmp_path, runner)))  # niente cookie → auto-registrazione
    reg = [c for c in runner.calls if any("register.php" in str(x) for x in c)]
    assert len(reg) == 1  # UNA sola registrazione usa-e-getta
    assert any(f.category == "flag" and "flag{end2end_c00kie}" in f.value for f in findings)


# --- Fix pass (revisione) --------------------------------------------------

def test_provided_cookie_attacks_path_endpoint(tmp_path):
    # Con --cookie + --path, l'endpoint attaccato è base+path (non la landing).
    runner = FakeRunner(outputs={"curl": "<h1>Welcome 73!</h1>"})
    ctx = _ctx(tmp_path, runner, cookie="login=eyJJRCI6NzN9", path="home.php")
    asyncio.run(CookieAttackUnit().run(ctx))
    joined = "\n".join(" ".join(str(x) for x in c) for c in runner.calls)
    assert "home.php" in joined


def test_auth_header_and_creds_applied_to_requests(tmp_path):
    runner = FakeRunner(outputs={"curl": "<h1>x</h1>"})
    ctx = _ctx(tmp_path, runner, cookie="login=eyJJRCI6NzN9")
    ctx.config.header = ["X-Token: abc"]
    ctx.config.creds = "user:pass"
    asyncio.run(CookieAttackUnit().run(ctx))
    joined = "\n".join(" ".join(str(x) for x in c) for c in runner.calls)
    assert "X-Token: abc" in joined
    assert "Authorization: Basic " in joined


def test_boolean_oracle_ignores_varying_headers(tmp_path):
    # Stesso body, header Date diversi tra 1=1 e 1=2 → NON iniettabile → niente nota.
    h1 = "HTTP/1.1 200 OK\r\nDate: Mon, 01 Jan 2026\r\n\r\n<h1>Welcome 73!</h1>"
    h2 = "HTTP/1.1 200 OK\r\nDate: Tue, 02 Jan 2026\r\n\r\n<h1>Welcome 73!</h1>"
    runner = FakeRunner(outputs={"curl": h1}, match={"AND 1=2": h2})
    ctx = _ctx(tmp_path, runner, cookie='login={"ID":73}')
    findings = asyncio.run(CookieAttackUnit().run(ctx))
    assert not any("iniettabile" in f.value for f in findings)


def test_target_cookie_prefers_unsigned_over_signed(tmp_path):
    from lampo.units.cookie_attack import _target_cookie
    jar = {"sess": _jwt({"ID": 5}), "login": "eyJJRCI6NzN9"}  # firmato prima, non firmato dopo
    name, tok = _target_cookie(jar)
    assert name == "login"
    assert tok.signed is False
