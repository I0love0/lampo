"""Evento di avanzamento emesso dal motore e dal runner verso la UI/CLI."""

from __future__ import annotations

from dataclasses import dataclass, field


@dataclass
class Event:
    kind: str  # unit_start | tool_start | tool_done | finding | flag | unit_done | done
    data: dict = field(default_factory=dict)
