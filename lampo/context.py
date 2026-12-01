"""Tipi del bersaglio e Ctx passato a ogni unit."""

from __future__ import annotations

import enum
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING

if TYPE_CHECKING:  # solo per i type hint, niente import a runtime (evita cicli)
    from lampo.config import RunConfig
    from lampo.flags import FlagMatcher
    from lampo.provenance import Store
    from lampo.runner import ToolRunner
    from lampo.wordlists import WordlistIndex


class TargetKind(enum.Enum):
    IP = "IP"
    HOST = "HOST"
    URL = "URL"
    FILE = "FILE"
    BLOB = "BLOB"  # testo/cifrato inline (non un file)


@dataclass
class Target:
    raw: str
    kind: TargetKind
    file_kind: str | None = None

    @property
    def path(self) -> Path | None:
        return Path(self.raw) if self.kind is TargetKind.FILE else None


@dataclass
class Ctx:
    target: "Target"
    config: "RunConfig"
    store: "Store"
    runner: "ToolRunner"
    wordlists: "WordlistIndex"
    flags: "FlagMatcher"
