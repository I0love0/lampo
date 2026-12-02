"""Esecutore async di tool esterni: timeout con kill, cache, tool mancante gestito,
eventi di avanzamento (tool_start/tool_done) e kill del sottoprocesso su cancel.
"""

from __future__ import annotations

import asyncio
import os
import shutil
import signal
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

    @staticmethod
    async def _terminate(proc) -> None:
        """Uccide il sottoprocesso E tutti i suoi figli (process group) e ne fa il
        reap senza restare appeso.

        `proc.kill()` colpisce solo il leader diretto: tool come hydra/sqlmap
        generano figli che sopravvivrebbero (continuando a colpire il bersaglio) e
        terrebbero aperte le pipe stdout/stderr, facendo restare appeso per sempre
        il drain successivo. Si uccide quindi l'intero gruppo con `killpg`, e il
        reap del leader ha comunque un tetto di tempo.
        """
        pgid = None
        if hasattr(os, "killpg"):
            try:
                pgid = os.getpgid(proc.pid)
            except (ProcessLookupError, OSError):
                pgid = None
        killed_group = False
        if pgid is not None:
            try:
                os.killpg(pgid, signal.SIGKILL)
                killed_group = True
            except (ProcessLookupError, PermissionError, OSError):
                killed_group = False
        if not killed_group:
            try:
                proc.kill()
            except ProcessLookupError:
                pass
        try:
            await asyncio.wait_for(proc.wait(), timeout=5)
        except (asyncio.TimeoutError, OSError):
            pass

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
                start_new_session=True,  # gruppo proprio: permette il killpg dell'intero albero
            )
        except (FileNotFoundError, PermissionError) as exc:
            self._emit_ev("tool_done", tool=cmd[0], returncode=127, timed_out=False, missing=True)
            return self._store(key, ToolResult(cmd, 127, "", str(exc), 0.0, missing=True))

        try:
            out, err = await asyncio.wait_for(proc.communicate(), timeout=timeout)
        except asyncio.TimeoutError:
            await self._terminate(proc)
            self._emit_ev("tool_done", tool=cmd[0], returncode=-9, timed_out=True, missing=False)
            return self._store(
                key, ToolResult(cmd, -9, "", "", time.monotonic() - start, timed_out=True)
            )
        except asyncio.CancelledError:
            # Annullati: non lasciare orfani né il sottoprocesso né i suoi figli.
            await self._terminate(proc)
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
