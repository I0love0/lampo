"""Caricatore di ricette dichiarative (TOML) per web/servizi.

Ogni file `*.toml` mappa un servizio/condizione a comandi, es.
    [ssh]
    enum = ["hydra -L {userlist} -P {passlist} ssh://{target}"]
"""

from __future__ import annotations

import tomllib
from pathlib import Path


def load_recipes(directory: Path | str) -> dict:
    d = Path(directory)
    out: dict = {}
    if not d.is_dir():
        return out
    for f in sorted(d.glob("*.toml")):
        try:
            with open(f, "rb") as fh:
                out.update(tomllib.load(fh))
        except (OSError, tomllib.TOMLDecodeError):
            continue
    return out


def default_recipes_dir() -> Path:
    return Path(__file__).parent / "recipes"
