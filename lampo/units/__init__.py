"""Sistema a unit (plugin per categoria) e registry.

Ogni unit dichiara `category` e `cost` (1=economico .. 5=costoso), dice se e'
applicabile con `matches(ctx)->priorita'|None` e produce `Finding` con `run(ctx)`.
Lo scheduler esegue prima priorita' alta, poi costo basso.
"""

from __future__ import annotations

from importlib import import_module

from lampo.provenance import Finding

# Moduli che contengono unit; importarli li auto-registra nel registry globale.
_UNIT_MODULES = (
    "crypto_decoders",
    "services_scan",
    "web_probe",
    "encoding",
    "stego",
    "forensics",
    "binary",
    "web_exploit",
    "cookie_attack",
)


class BaseUnit:
    category: str = "generic"
    cost: int = 1
    label: str = ""        # nome leggibile per la GUI
    description: str = ""   # una riga di descrizione per la GUI

    def matches(self, ctx) -> int | None:  # priorita' o None se non applicabile
        raise NotImplementedError

    async def run(self, ctx) -> list[Finding]:
        raise NotImplementedError


class UnitRegistry:
    def __init__(self):
        self._classes: list[type[BaseUnit]] = []

    def register(self, cls: type[BaseUnit]) -> type[BaseUnit]:
        if cls not in self._classes:
            self._classes.append(cls)
        return cls

    def applicable(self, ctx) -> list[tuple[int, BaseUnit]]:
        out: list[tuple[int, BaseUnit]] = []
        for cls in self._classes:
            inst = cls()
            pr = inst.matches(ctx)
            if pr is not None:
                out.append((pr, inst))
        out.sort(key=lambda t: (-t[0], t[1].cost))
        return out

    def classes(self) -> list[type[BaseUnit]]:
        return list(self._classes)

    def select(self, names) -> list[tuple[int, BaseUnit]]:
        """Forza le unit con i nomi dati (bypass matches), per la run selettiva."""
        out: list[tuple[int, BaseUnit]] = []
        for cls in self._classes:
            if cls.__name__ in set(names):
                out.append((1, cls()))
        out.sort(key=lambda t: t[1].cost)
        return out


# Registry globale: i moduli unit vi si registrano con @register.
registry = UnitRegistry()


def register(cls: type[BaseUnit]) -> type[BaseUnit]:
    return registry.register(cls)


def discover() -> UnitRegistry:
    """Importa i moduli unit noti perche' si registrino; ritorna il registry globale."""
    for name in _UNIT_MODULES:
        try:
            import_module(f"lampo.units.{name}")
        except Exception:
            pass
    return registry
