"""Test CLI per l'opzione --proxy."""

from lampo.cli import _parse


def test_parse_proxy_flag():
    assert _parse(["x", "--proxy", "127.0.0.1:8080"]).proxy == "127.0.0.1:8080"


def test_parse_proxy_defaults_none():
    assert _parse(["x"]).proxy is None
