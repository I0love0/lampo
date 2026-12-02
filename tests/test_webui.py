import asyncio
import base64

from lampo.web.runner import RunManager, RunActiveError


def _double_b64(s: str) -> str:
    return base64.b64encode(base64.b64encode(s.encode())).decode()


async def _drain(agen):
    out = []
    async for e in agen:
        out.append(e)
    return out


def test_runmanager_runs_and_streams(tmp_path):
    rm = RunManager(base_outdir=tmp_path)

    async def scenario():
        rid = await rm.start(_double_b64("flag{rm}"), {"flag_format": r"flag\{[^}]+\}"})
        evs = await _drain(rm.events(rid))
        return rid, evs

    rid, evs = asyncio.run(scenario())
    assert any(e.kind == "flag" and e.data["value"] == "flag{rm}" for e in evs)
    assert evs[-1].kind == "done"
    assert rm.result(rid).flag == "flag{rm}"


def test_runmanager_rejects_second_active_run(tmp_path):
    rm = RunManager(base_outdir=tmp_path)

    async def scenario():
        rid1 = await rm.start(_double_b64("flag{a}"), {"flag_format": r"flag\{[^}]+\}"})
        try:
            await rm.start(_double_b64("flag{b}"), {"flag_format": r"flag\{[^}]+\}"})
            result = "no-reject"
        except RunActiveError:
            result = "rejected"
        await _drain(rm.events(rid1))
        return result

    assert asyncio.run(scenario()) == "rejected"


from pathlib import Path

from fastapi.testclient import TestClient

from lampo.web.app import create_app, sanitize_upload_name


def _run_to_completion(client, rid):
    with client.stream("GET", f"/api/events/{rid}") as r:
        for _ in r.iter_lines():
            pass


def test_api_run_and_report(tmp_path):
    rm = RunManager(base_outdir=tmp_path)
    client = TestClient(create_app(run_manager=rm))
    rid = client.post(
        "/api/run",
        json={"target": _double_b64("flag{ui}"), "flag_format": r"flag\{[^}]+\}"},
    ).json()["run_id"]
    _run_to_completion(client, rid)
    rep = client.get(f"/api/report/{rid}")
    assert rep.status_code == 200
    assert "flag{ui}" in rep.text


class _BusyRM(RunManager):
    async def start(self, *a, **k):
        raise RunActiveError("busy")


def test_api_run_returns_409_when_busy(tmp_path):
    client = TestClient(create_app(run_manager=_BusyRM(tmp_path)))
    r = client.post("/api/run", json={"target": "x"})
    assert r.status_code == 409


def test_sanitize_upload_name():
    n = sanitize_upload_name("-rf; ../../etc/passwd")
    assert not n.startswith("-")
    assert "/" not in n
    assert ".." not in n


def test_api_upload_sanitizes(tmp_path):
    client = TestClient(create_app(run_manager=RunManager(base_outdir=tmp_path)))
    r = client.post("/api/upload", files={"file": ("../../evil-.png", b"data", "image/png")})
    path = Path(r.json()["path"])
    assert path.read_bytes() == b"data"
    assert "uploads" in str(path)
    assert ".." not in path.name


def test_index_and_static_served(tmp_path):
    client = TestClient(create_app(base_outdir=tmp_path / "web"))
    body = client.get("/").text
    assert "lampo" in body.lower()
    assert 'id="target"' in body  # la HUD ha la barra di lancio (non piu' un <form>)
    js = client.get("/static/app.js").text
    assert "/api/events" in js


def test_launcher_parse():
    from lampo.web.__main__ import _parse

    ns = _parse(["--port", "9000", "--no-open"])
    assert ns.port == 9000
    assert ns.no_open is True


def test_api_bad_level_returns_400_and_frees_slot(tmp_path):
    rm = RunManager(base_outdir=tmp_path)
    client = TestClient(create_app(run_manager=rm))
    r = client.post("/api/run", json={"target": "x", "level": "bogus"})
    assert r.status_code == 400
    # lo slot NON deve restare incastrato: una run valida parte
    rid = client.post(
        "/api/run",
        json={"target": _double_b64("flag{ok}"), "flag_format": r"flag\{[^}]+\}"},
    ).json()["run_id"]
    assert rid


def test_api_units_lists_categories(tmp_path):
    client = TestClient(create_app(base_outdir=tmp_path / "web"))
    units = client.get("/api/units").json()
    names = {u["name"] for u in units}
    assert {"DecoderChainUnit", "WebProbeUnit", "StegoUnit"} <= names
    assert all("category" in u and "label" in u for u in units)
    # La nuova unit deve avere label/descrizione leggibili nella GUI (non il nome classe).
    info = {u["name"]: u for u in units}
    assert info["CookieAttackUnit"]["label"] == "Attacco cookie"
    assert info["CookieAttackUnit"]["description"]


def test_registry_select_forces_unit():
    from lampo.units import discover

    reg = discover()
    sel = reg.select(["DecoderChainUnit"])
    assert len(sel) == 1
    assert sel[0][1].__class__.__name__ == "DecoderChainUnit"


def test_api_run_with_selected_units(tmp_path):
    rm = RunManager(base_outdir=tmp_path)
    client = TestClient(create_app(run_manager=rm))
    rid = client.post("/api/run", json={
        "target": _double_b64("flag{sel}"), "flag_format": r"flag\{[^}]+\}",
        "units": ["DecoderChainUnit"],
    }).json()["run_id"]
    _run_to_completion(client, rid)
    assert "flag{sel}" in client.get(f"/api/report/{rid}").text


def test_hud_served_with_sections_and_endpoints(tmp_path):
    client = TestClient(create_app(base_outdir=tmp_path / "web"))
    body = client.get("/").text
    assert 'id="sections"' in body
    assert "selezionati" in body.lower()
    js = client.get("/static/app.js").text
    assert "/api/units" in js
    assert "/api/run" in js


def _client(tmp_path):
    from fastapi.testclient import TestClient
    from lampo.web.app import create_app
    return TestClient(create_app(base_outdir=tmp_path))


def test_api_wordlists_lists_roles(tmp_path):
    data = _client(tmp_path).get("/api/wordlists").json()
    roles = {d["role"] for d in data}
    assert "web_dirs" in roles and "passwords" in roles
    for d in data:
        assert "file" in d and "tiers" in d  # file puo' essere None se SecLists assente


def test_api_run_forwards_wordlist_keys():
    import lampo.web.app as app_mod
    for k in ("tier", "wordlists", "wordlist_dirs"):
        assert k in app_mod._RUN_OPT_KEYS


def test_runmanager_applies_wordlist_opts(tmp_path, monkeypatch):
    from pathlib import Path

    import lampo.web.runner as R
    from lampo.scheduler import RunResult

    seen = {}

    class FakeEngine:
        def __init__(self, *a, **k):
            pass

        async def run(self, ctx):
            seen["tier"] = ctx.config.tier
            seen["overrides"] = dict(ctx.wordlists.overrides)
            return RunResult([], None, False)

    monkeypatch.setattr(R, "Engine", FakeEngine)
    rm = R.RunManager(base_outdir=tmp_path)

    async def scenario():
        rid = await rm.start("10.0.0.9", {
            "tier": "large", "wordlists": {"passwords": "/tmp/p.txt"},
            "wordlist_dirs": [str(tmp_path)], "flag_format": r"flag\{[^}]+\}",
        })
        await rm.runs[rid].finished.wait()

    asyncio.run(scenario())
    assert seen["tier"] == "large"
    assert seen["overrides"].get("passwords") == Path("/tmp/p.txt")


def test_index_and_app_have_wordlist_controls(tmp_path):
    client = _client(tmp_path)
    html = client.get("/").text
    assert 'id="tier"' in html
    assert 'id="wordlists"' in html
    app_js = client.get("/static/app.js").text
    assert "/api/wordlists" in app_js


def test_api_run_tolerates_bad_wordlist_dirs(tmp_path):
    client = _client(tmp_path)
    r = client.post("/api/run", json={
        "target": _double_b64("flag{x}"), "flag_format": r"flag\{[^}]+\}",
        "wordlist_dirs": [5, str(tmp_path)],
    })
    assert r.status_code == 200


# ---- Phase C: proxy upstream (Burp) nella GUI ----

def test_api_run_forwards_proxy_key():
    import lampo.web.app as app_mod
    assert "proxy" in app_mod._RUN_OPT_KEYS


def test_runmanager_applies_proxy_opt(tmp_path, monkeypatch):
    import lampo.web.runner as R
    from lampo.scheduler import RunResult

    seen = {}

    class FakeEngine:
        def __init__(self, *a, **k):
            pass

        async def run(self, ctx):
            seen["proxy"] = ctx.config.proxy
            return RunResult([], None, False)

    monkeypatch.setattr(R, "Engine", FakeEngine)
    rm = R.RunManager(base_outdir=tmp_path)

    async def scenario():
        rid = await rm.start("10.0.0.9", {"proxy": "127.0.0.1:8080", "flag_format": r"flag\{[^}]+\}"})
        await rm.runs[rid].finished.wait()

    asyncio.run(scenario())
    assert seen["proxy"] == "http://127.0.0.1:8080"


def test_index_and_app_have_proxy_control(tmp_path):
    client = _client(tmp_path)
    html = client.get("/").text
    assert 'id="proxy"' in html
    app_js = client.get("/static/app.js").text
    assert "proxy" in app_js
