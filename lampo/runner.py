"""Esecutore async di tool esterni: timeout con kill, cache, tool mancante gestito,
eventi di avanzamento (tool_start/tool_done) e kill del sottoprocesso su cancel.
"""

from __future__ import annotations

import asyncio
import shutil
import time
from dataclasses import dataclass

from lampo.events import Event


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
    def __init__(self, cache: dict | None = None, emit=None):
        self.cache = cache
        self._emit = emit

    @staticmethod
    def which(tool: str) -> str | None:
        return shutil.which(tool)

    def _emit_ev(self, kind: str, **data) -> None:
        if self._emit is not None:
            self._emit(Event(kind, data))

    async def run(self, cmd: list[str], timeout: float) -> ToolResult:
        key = tuple(cmd)
        if self.cache is not None and key in self.cache:
            return self.cache[key]

        self._emit_ev("tool_start", tool=cmd[0], cmd=list(cmd))

        if self.which(cmd[0]) is None:
            self._emit_ev("tool_done", tool=cmd[0], returncode=127, timed_out=False, missing=True)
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
            self._emit_ev("tool_done", tool=cmd[0], returncode=127, timed_out=False, missing=True)
            return self._store(key, ToolResult(cmd, 127, "", str(exc), 0.0, missing=True))

        try:
            out, err = await asyncio.wait_for(proc.communicate(), timeout=timeout)
        except asyncio.TimeoutError:
            proc.kill()
            try:
                await proc.communicate()
            except Exception:
                pass
            self._emit_ev("tool_done", tool=cmd[0], returncode=-9, timed_out=True, missing=False)
            return self._store(
                key, ToolResult(cmd, -9, "", "", time.monotonic() - start, timed_out=True)
            )
        except asyncio.CancelledError:
            # Annullati: non lasciare orfano il sottoprocesso.
            proc.kill()
            try:
                await proc.wait()
            except Exception:
                pass
            raise

        res = ToolResult(
            cmd,
            proc.returncode if proc.returncode is not None else 0,
            out.decode(errors="replace"),
            err.decode(errors="replace"),
            time.monotonic() - start,
        )
        self._emit_ev("tool_done", tool=cmd[0], returncode=res.returncode, timed_out=False, missing=False)
        return self._store(key, res)

    def _store(self, key: tuple, res: ToolResult) -> ToolResult:
        if self.cache is not None:
            self.cache[key] = res
        return res
