"""Esecutore async di tool esterni: timeout con kill, cache, tool mancante gestito.

Un binario assente dal PATH non e' un crash: ritorna un ToolResult con
`missing=True` (la unit chiamante lo tradurra' in "non disponibile").
"""

from __future__ import annotations

import asyncio
import shutil
import time
from dataclasses import dataclass, field


@dataclass
class ToolResult:
    cmd: list[str]
    returncode: int
    stdout: str
    stderr: str
    duration: float
    timed_out: bool = False
    missing: bool = False


class ToolRunner:
    def __init__(self, cache: dict | None = None):
        # cache None = disabilitata; altrimenti dict chiave=tuple(cmd) -> ToolResult
        self.cache = cache

    @staticmethod
    def which(tool: str) -> str | None:
        return shutil.which(tool)

    async def run(self, cmd: list[str], timeout: float) -> ToolResult:
        key = tuple(cmd)
        if self.cache is not None and key in self.cache:
            return self.cache[key]

        if self.which(cmd[0]) is None:
            res = ToolResult(cmd, 127, "", f"{cmd[0]}: comando non trovato", 0.0, missing=True)
            return self._store(key, res)

        start = time.monotonic()
        try:
            proc = await asyncio.create_subprocess_exec(
                *cmd,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE,
            )
        except (FileNotFoundError, PermissionError) as exc:
            return self._store(key, ToolResult(cmd, 127, "", str(exc), 0.0, missing=True))

        try:
            out, err = await asyncio.wait_for(proc.communicate(), timeout=timeout)
        except asyncio.TimeoutError:
            proc.kill()
            try:
                await proc.communicate()
            except Exception:
                pass
            return self._store(
                key, ToolResult(cmd, -9, "", "", time.monotonic() - start, timed_out=True)
            )

        res = ToolResult(
            cmd,
            proc.returncode if proc.returncode is not None else 0,
            out.decode(errors="replace"),
            err.decode(errors="replace"),
            time.monotonic() - start,
        )
        return self._store(key, res)

    def _store(self, key: tuple, res: ToolResult) -> ToolResult:
        if self.cache is not None:
            self.cache[key] = res
        return res
