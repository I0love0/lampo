"""Configurazione di una run e livelli di invasività."""

from __future__ import annotations

import enum
from dataclasses import dataclass, field
from pathlib import Path

from lampo.proxy import canonical

# Regex flag di default: formati CTF comuni. Sovrascrivibile con --flag-format.
DEFAULT_FLAG_RE = r"(?:flag|FLAG|HTB|THM|CTF)\{[^}]+\}"


class Level(enum.Enum):
    """Profondita'/invasivita' di una run. Regola anche la concorrenza."""

    SAFE = "safe"
    SOLVE = "solve"
    AGGRESSIVE = "aggressive"


# Concorrenza verso il bersaglio per livello (anche "gentilezza").
CONCURRENCY: dict[Level, int] = {
    Level.SAFE: 4,
    Level.SOLVE: 8,
    Level.AGGRESSIVE: 16,
}


@dataclass
class RunConfig:
    """Parametri immutabili di una singola run."""

    level: Level
    outdir: Path
    concurrency: int
    max_time: int | None = None
    flag_format: str = DEFAULT_FLAG_RE
    cookie: str | None = None
    header: list[str] = field(default_factory=list)
    creds: str | None = None
    port: int | None = None
    path: str | None = None
    url: str | None = None
    # auto-submit (opt-in): la run invia il flag solo se platform + submit_url sono dati
    platform: str | None = None  # "ctfd" | "rctf"
    submit_url: str | None = None
    challenge_id: str | None = None
    submit_token: str | None = None
    # run selettiva (GUI): se valorizzata, esegue solo queste unit (forzate)
    select_units: list[str] | None = None
    # tier wordlist globale per-run (GUI/CLI): se valido vince sul tier da livello
    tier: str | None = None
    # proxy upstream opzionale (es. Burp 127.0.0.1:8080): se dato instrada i tool HTTP
    proxy: str | None = None

    _TIERS = ("small", "medium", "large")

    def __post_init__(self) -> None:
        if self.proxy:
            self.proxy = canonical(self.proxy)

    def wl_tier(self) -> str:
        """Scaglione wordlist effettivo: `tier` se valido, altrimenti dal livello."""
        if self.tier in self._TIERS:
            return self.tier
        return "large" if self.level is Level.AGGRESSIVE else "small"

    @classmethod
    def for_level(cls, level: Level, **over) -> "RunConfig":
        """Costruisce una RunConfig con la concorrenza del livello.

        `over` fornisce `outdir` (obbligatorio) e sovrascrive qualsiasi campo,
        es. `RunConfig.for_level(Level.SOLVE, outdir=p, max_time=600)`.
        """
        kw: dict = {"level": level, "concurrency": CONCURRENCY[level]}
        kw.update(over)
        return cls(**kw)
