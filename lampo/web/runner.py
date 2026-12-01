"""RunManager: una sola run attiva, eventi bufferizzati per riconnessione, cancel.

Esegue `Engine.run` in un task di sfondo con un `emit` che accoda gli Event in un
buffer per `run_id`; `events()` li rigioca e poi segue il live fino a `done`.
"""

from __future__ import annotations

import asyncio
import uuid
from dataclasses import dataclass, field
from pathlib import Path

from lampo.config import DEFAULT_FLAG_RE, Level, RunConfig
from lampo.context import Ctx
from lampo.detect import detect_target
from lampo.events import Event
from lampo.flags import FlagMatcher
from lampo.provenance import Store
from lampo.report import Reporter
from lampo.runner import ToolRunner
from lampo.scheduler import Engine, RunResult
from lampo.units import discover
from lampo.wordlists import WordlistIndex


class RunActiveError(RuntimeError):
    """Una run è già in corso: non se ne avvia un'altra."""


@dataclass
class _RunState:
    buffer: list[Event] = field(default_factory=list)
    updated: asyncio.Event = field(default_factory=asyncio.Event)
    finished: asyncio.Event = field(default_factory=asyncio.Event)
    task: asyncio.Task | None = None
    result: RunResult | None = None
    store: Store | None = None
    done: bool = False
    cancelled: bool = False
    outdir: Path | None = None


class RunManager:
    def __init__(self, base_outdir: Path | str):
        self.base_outdir = Path(base_outdir)
        self.runs: dict[str, _RunState] = {}
        self._active: str | None = None

    def has_active(self) -> bool:
        return self._active is not None and not self.runs[self._active].done

    async def start(self, target_raw: str, opts: dict | None = None) -> str:
        if self.has_active():
            raise RunActiveError("una run è già in corso")
        opts = opts or {}
        try:
            level = Level(opts.get("level", "solve"))
        except ValueError:
            raise ValueError(f"livello non valido: {opts.get('level')!r}")

        run_id = uuid.uuid4().hex[:12]
        st = _RunState()
        st.outdir = self.base_outdir / run_id

        def emit_cb(event: Event) -> None:
            st.buffer.append(event)
            st.updated.set()

        cfg = RunConfig.for_level(
            level,
            outdir=st.outdir,
            tier=opts.get("tier"),
            max_time=opts.get("max_time"),
            flag_format=opts.get("flag_format", DEFAULT_FLAG_RE),
            cookie=opts.get("cookie"),
            header=opts.get("header") or [],
            creds=opts.get("creds"),
            port=opts.get("port"),
            path=opts.get("path"),
            url=opts.get("url"),
            proxy=opts.get("proxy"),
            select_units=opts.get("units"),
        )
        target = detect_target(target_raw)
        store = Store(st.outdir)
        st.store = store
        wordlists = WordlistIndex.from_config(
            extra_dirs=opts.get("wordlist_dirs"),
            extra_overrides=opts.get("wordlists"),
        )
        ctx = Ctx(
            target, cfg, store, ToolRunner(cache={}, emit=emit_cb),
            wordlists, FlagMatcher(cfg.flag_format),
        )
        engine = Engine(discover(), cfg, emit=emit_cb)

        async def _run() -> None:
            try:
                st.result = await engine.run(ctx)
            except asyncio.CancelledError:
                st.cancelled = True
                st.buffer.append(Event("done", {"flag": None, "cancelled": True}))
                st.updated.set()
            finally:
                try:
                    Reporter().write(
                        st.store, st.result or RunResult([], None, st.cancelled), st.outdir
                    )
                except Exception:
                    pass
                st.done = True
                st.finished.set()
                st.updated.set()

        # Occupa lo slot SOLO dopo che tutta la costruzione fallibile e' riuscita:
        # cosi' un input malformato non lascia _active incastrato (409 perpetuo).
        self.runs[run_id] = st
        self._active = run_id
        st.task = asyncio.create_task(_run())
        return run_id

    async def events(self, run_id: str):
        st = self.runs[run_id]
        idx = 0
        while True:
            while idx < len(st.buffer):
                yield st.buffer[idx]
                idx += 1
            if st.finished.is_set():
                while idx < len(st.buffer):
                    yield st.buffer[idx]
                    idx += 1
                break
            st.updated.clear()
            if idx < len(st.buffer) or st.finished.is_set():
                continue
            await st.updated.wait()

    async def cancel(self, run_id: str) -> bool:
        st = self.runs.get(run_id)
        if st is None or st.task is None or st.done:
            return False
        st.task.cancel()
        return True

    def result(self, run_id: str) -> RunResult | None:
        st = self.runs.get(run_id)
        return st.result if st else None
