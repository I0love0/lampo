"""Store di provenienza: ogni finding porta da dove viene; output grezzi in loot/."""

from __future__ import annotations

import sqlite3
from dataclasses import dataclass
from pathlib import Path

# Valori ammessi per Finding.source.
SOURCE_TARGET = "TARGET"       # viene dal bersaglio o dal loot: puo' validare un flag
SOURCE_OUR_INPUT = "OUR_INPUT"  # viene da un nostro input: non valida mai un flag
SOURCE_META = "META"            # nota del tool (es. "non disponibile")


@dataclass
class Finding:
    value: str
    category: str
    tool: str
    command: str
    output_ref: str | None
    rationale: str
    source: str
    ts: float


class Store:
    """Persistenza per sessione: SQLite + cartella loot/ per gli output grezzi."""

    _COLS = "value,category,tool,command,output_ref,rationale,source,ts"

    def __init__(self, session_dir: Path | str):
        self.session_dir = Path(session_dir)
        self.loot_dir = self.session_dir / "loot"
        self.loot_dir.mkdir(parents=True, exist_ok=True)
        self.db_path = self.session_dir / "session.db"
        self._conn = sqlite3.connect(str(self.db_path))
        self._conn.execute(
            "CREATE TABLE IF NOT EXISTS findings "
            "(value TEXT, category TEXT, tool TEXT, command TEXT, "
            "output_ref TEXT, rationale TEXT, source TEXT, ts REAL)"
        )
        self._conn.commit()

    def save_output(self, name: str, data: bytes) -> str:
        """Salva un output grezzo in loot/ e ritorna un ref relativo (es. 'loot/x')."""
        dest = self.loot_dir / name
        i = 1
        while dest.exists():
            dest = self.loot_dir / f"{i}-{name}"
            i += 1
        dest.write_bytes(data)
        return f"loot/{dest.name}"

    def add(self, f: Finding) -> None:
        self._conn.execute(
            f"INSERT INTO findings ({self._COLS}) VALUES (?,?,?,?,?,?,?,?)",
            (f.value, f.category, f.tool, f.command, f.output_ref, f.rationale, f.source, f.ts),
        )
        self._conn.commit()

    def all(self) -> list[Finding]:
        cur = self._conn.execute(f"SELECT {self._COLS} FROM findings")
        return [Finding(*row) for row in cur.fetchall()]

    def by_category(self, cat: str) -> list[Finding]:
        return [f for f in self.all() if f.category == cat]
