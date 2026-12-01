"""Test per lampo.proxy: helper puri (canonical, proxy_args) + reachability."""

import asyncio

from lampo.proxy import canonical, proxy_args, proxy_reachable


# ---- canonical ----

def test_canonical_bare_host_gets_scheme_and_port():
    assert canonical("127.0.0.1") == "http://127.0.0.1:8080"


def test_canonical_host_port_gets_scheme():
    assert canonical("localhost:8080") == "http://localhost:8080"


def test_canonical_full_url_unchanged():
    assert canonical("http://10.0.0.1:9000") == "http://10.0.0.1:9000"


def test_canonical_idempotent():
    once = canonical("127.0.0.1")
    assert canonical(once) == once


def test_canonical_strips_whitespace():
    assert canonical("  127.0.0.1  ") == "http://127.0.0.1:8080"


# ---- proxy_args ----

def test_proxy_args_falsy_returns_empty_for_every_tool():
    for tool in ("curl", "feroxbuster", "nuclei", "sqlmap", "whatweb", "unknown"):
        assert proxy_args(tool, None) == []
        assert proxy_args(tool, "") == []


def test_proxy_args_curl():
    assert proxy_args("curl", "http://127.0.0.1:8080") == ["-x", "http://127.0.0.1:8080", "-k"]


def test_proxy_args_feroxbuster():
    assert proxy_args("feroxbuster", "http://127.0.0.1:8080") == [
        "--proxy", "http://127.0.0.1:8080", "--insecure",
    ]


def test_proxy_args_nuclei():
    assert proxy_args("nuclei", "http://127.0.0.1:8080") == ["-proxy", "http://127.0.0.1:8080"]


def test_proxy_args_sqlmap():
    assert proxy_args("sqlmap", "http://127.0.0.1:8080") == ["--proxy", "http://127.0.0.1:8080"]


def test_proxy_args_whatweb_strips_scheme():
    assert proxy_args("whatweb", "http://127.0.0.1:8080") == ["--proxy", "127.0.0.1:8080"]


def test_proxy_args_unknown_tool_is_empty():
    assert proxy_args("hydra", "http://127.0.0.1:8080") == []


# ---- proxy_reachable ----

def test_proxy_reachable_true_against_listener():
    async def scenario():
        server = await asyncio.start_server(lambda r, w: None, "127.0.0.1", 0)
        port = server.sockets[0].getsockname()[1]
        try:
            return await proxy_reachable(f"127.0.0.1:{port}")
        finally:
            server.close()
            await server.wait_closed()

    assert asyncio.run(scenario()) is True


def test_proxy_reachable_false_against_closed_port():
    assert asyncio.run(proxy_reachable("127.0.0.1:1")) is False
