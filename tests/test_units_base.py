import asyncio

from lampo.units import BaseUnit, UnitRegistry
from lampo.provenance import Finding


class _Web(BaseUnit):
    category = "web"
    cost = 1

    def matches(self, ctx):
        return 10

    async def run(self, ctx):
        return [Finding("x", "web", "t", "cmd", None, "r", "META", 0.0)]


class _Crypto(BaseUnit):
    category = "crypto"
    cost = 3

    def matches(self, ctx):
        return 10

    async def run(self, ctx):
        return []


def test_registry_orders_by_priority_then_cost():
    reg = UnitRegistry()
    reg.register(_Crypto)
    reg.register(_Web)
    units = reg.applicable(object())
    # stessa priorita' 10 -> costo piu' basso prima: _Web (1) poi _Crypto (3)
    assert [u.__class__ for _, u in units] == [_Web, _Crypto]
    # la unit applicabile funziona davvero
    assert asyncio.run(units[0][1].run(object()))[0].value == "x"


def test_non_matching_unit_excluded():
    reg = UnitRegistry()

    class _No(BaseUnit):
        category = "web"
        cost = 1

        def matches(self, ctx):
            return None

        async def run(self, ctx):
            return []

    reg.register(_No)
    assert reg.applicable(object()) == []
