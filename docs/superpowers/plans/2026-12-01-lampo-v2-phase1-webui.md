# lampo v2 — Fase 1: streaming motore + Web UI — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Una GUI web locale che pilota il motore lampo esistente: inserisci un bersaglio o carichi un file, premi Avvia, guardi l'avanzamento dal vivo (ogni comando che parte, ogni finding), vedi il flag e il report con provenienza.

**Architecture:** Si aggiunge al motore v1 un canale di eventi (`emit(Event)`), chiamato da `Engine` (unit_start/finding/flag/unit_done/done) e da `ToolRunner` (tool_start/tool_done); `emit=None` lascia il comportamento v1 identico. Una `RunManager` esegue `Engine.run` in un task di sfondo con una sola run attiva, bufferizzando gli Event per riconnessione. FastAPI serve una pagina singola e gli endpoint; SSE trasporta gli Event al browser. La CLI usa lo stesso canale per l'output live.

**Tech Stack:** Python 3.13, FastAPI, uvicorn, asyncio, SSE; test con pytest + FastAPI TestClient (httpx). Riusa motore/unit/report v1 senza cambiarne i contratti.

**Spec:** `docs/superpowers/specs/2026-12-01-lampo-v2-webui-categories-design.md`

## Global Constraints

- **Python 3.13**; si riusa il motore v1; **nessun cambio di firma** a `BaseUnit.run` o alle unit esistenti.
- **Nuove dipendenze** (installarle in fase di esecuzione, aggiornare `pyproject.toml`): `fastapi`, `uvicorn[standard]`, e `httpx` per i test.
- **`emit=None` deve preservare ESATTAMENTE il comportamento v1**: tutti i 38 test v1 restano verdi.
- **Server solo loopback**: bind `127.0.0.1`; **porta default 8900**; apertura browser automatica (entrambe sovrascrivibili).
- **Una sola run attiva** per volta; una nuova run mentre una è in corso → rifiutata (409) con messaggio. Gli Event sono **bufferizzati per `run_id`** e rigiocati a chi si connette dopo.
- **Annullamento**: `task.cancel()` sul task di sfondo; `ToolRunner` uccide il sottoprocesso in volo su `CancelledError`.
- **Upload sicuro**: nome file ridotto a basename, niente traversal, niente `-` iniziale passato ai tool, dimensione massima; salvato in una dir per-run.
- **Nessuna IA visibile**; provenienza e regola flag invariate.

## Review Focus

- **Seconda run mentre una è attiva** → rifiutata pulita (409), nessun crash/overlap → Task 4.
- **Client SSE connesso a run già finita** → Event bufferizzati rigiocati, poi stream chiuso → Task 4 + Task 5.
- **Annullamento a metà** → task di sfondo cancellato e sottoprocesso ucciso (niente orfani) → Task 2 + Task 4.
- **Upload con nome ostile** (`-rf`, `../../etc/x`) → sanificato, scritto solo nella dir di upload, mai interpretato come opzione → Task 5.
- **`emit=None` / chiamanti v1** → motore e runner identici alla v1 (nessun crash) → Task 1 + Task 2.

---

### Task 1: Tipo Event + emit nel motore

**Files:**
- Create: `lampo/events.py`
- Modify: `lampo/scheduler.py` (Engine)
- Test: `tests/test_events_engine.py`

**Interfaces:**
- Produces: `@dataclass Event(kind: str, data: dict)`; `Engine(registry, config, emit: Callable[[Event], None] | None = None)`. Durante `run`, emette `Event("unit_start",{"category","cost"})` prima di una unit, `Event("finding",{...})` per ogni finding, `Event("flag",{"value"})` sul flag validato, `Event("unit_done",{"category"})` a fine unit, `Event("done",{"flag"})` a fine run. `emit=None` → nessuna chiamata.

- [ ] **Step 1: Write the failing test** — una Engine con un `emit` che accumula gli Event: una unit finta con un flag validato produce la sequenza che contiene `finding`, `flag`, `done` con `data["flag"]` giusto.

```python
events = []
res = asyncio.run(Engine(reg, cfg, emit=events.append).run(ctx))
kinds = [e.kind for e in events]
assert "finding" in kinds and "flag" in kinds and kinds[-1] == "done"
```

- [ ] **Step 2: Run it, verify it fails** — `pytest tests/test_events_engine.py -q` → FAIL.
- [ ] **Step 3: Implement** `Event` in `lampo/events.py`; aggiungi `emit` a `Engine` e le chiamate nei punti indicati (guardate da `if self._emit:`).
- [ ] **Step 4: Run tests** → PASS; poi `pytest -q` (tutti i 38 v1 + nuovo) verdi.
- [ ] **Step 5: Commit** — `"feat(v2): event channel in engine"`.

---

### Task 2: emit nel ToolRunner + kill del sottoprocesso su cancel

**Files:**
- Modify: `lampo/runner.py`
- Test: `tests/test_runner_emit.py`

**Interfaces:**
- Produces: `ToolRunner(cache=None, emit: Callable[[Event], None] | None = None)`. `run` emette `Event("tool_start",{"tool","cmd"})` prima di eseguire e `Event("tool_done",{"tool","returncode","timed_out","missing"})` dopo. Su `CancelledError` il sottoprocesso in volo viene ucciso in un `finally`.

- [ ] **Step 1: Write the failing test**

```python
events = []
r = asyncio.run(ToolRunner(emit=events.append).run(["echo","x"], timeout=5))
assert any(e.kind == "tool_start" and e.data["tool"] == "echo" for e in events)

async def _cancel():
    rn = ToolRunner()
    t = asyncio.create_task(rn.run(["sleep","5"], timeout=30))
    await asyncio.sleep(0.1); t.cancel()
    try: await t
    except asyncio.CancelledError: pass
# nessun processo 'sleep 5' sopravvive (verifica via psutil/pgrep opzionale o che non lanci eccezioni)
```

- [ ] **Step 2: Run it, verify it fails** → FAIL.
- [ ] **Step 3: Implement** emit e il `try/finally` con `proc.kill()` su cancel in `ToolRunner.run`.
- [ ] **Step 4: Run tests** → PASS; `pytest -q` verde.
- [ ] **Step 5: Commit** — `"feat(v2): tool-level events + kill on cancel"`.

---

### Task 3: Output live nella CLI (Reporter.render_event)

**Files:**
- Modify: `lampo/report.py`, `lampo/cli.py`
- Test: `tests/test_cli_live.py`

**Interfaces:**
- Consumes: `Event` (T1).
- Produces: `Reporter.render_event(event) -> None` (stampa una riga concisa per `tool_start`/`finding`/`flag`); `cli.main` costruisce `emit=Reporter().render_event` e lo passa a `Engine` e `ToolRunner`.

- [ ] **Step 1: Write the failing test** — `main([blob,...])` stampa, oltre al flag, almeno una riga live (es. contiene "decoder" o "[crypto]"); nessuna traccia IA.

```python
rc = main([double_b64("flag{live}"), "-o", str(tmp_path), "--flag-format", r"flag\{[^}]+\}"])
out = capsys.readouterr().out
assert "flag{live}" in out and ("[crypto]" in out or "finding" in out.lower())
```

- [ ] **Step 2: Run it, verify it fails** → FAIL.
- [ ] **Step 3: Implement** `render_event` e il wiring in `cli.main`.
- [ ] **Step 4: Run tests** → PASS; `pytest -q` verde.
- [ ] **Step 5: Commit** — `"feat(v2): live terminal output via event channel"`.

---

### Task 4: RunManager (una run attiva, run_id, buffer SSE, cancel)

**Files:**
- Create: `lampo/web/__init__.py`, `lampo/web/runner.py` (RunManager)
- Test: `tests/test_webui.py` (parte RunManager)

**Interfaces:**
- Produces: `class RunManager` con `async start(target, opts) -> str` (run_id; `RuntimeError`/stato se una run è già attiva), `async events(run_id) -> AsyncIterator[Event]` (rigioca il buffer poi segue il live fino a `done`), `async cancel(run_id) -> bool`, `result(run_id) -> RunResult|None`. Stato per `run_id`: `{queue, buffer, task, store, cancelled}`. Costruisce `Ctx`/`Engine`/`ToolRunner` con `emit` che accoda gli Event.

- [ ] **Step 1: Write the failing test**

```python
rm = RunManager(base_outdir=tmp_path)
rid = asyncio.run(rm.start(double_b64("flag{rm}"), {"flag_format": r"flag\{[^}]+\}"}))
evs = asyncio.run(_drain(rm.events(rid)))           # helper: raccoglie fino a 'done'
assert any(e.kind == "flag" for e in evs)
assert rm.result(rid).flag == "flag{rm}"
# seconda run mentre è attiva -> rifiutata (quando simulata attiva)
```

- [ ] **Step 2: Run it, verify it fails** → FAIL.
- [ ] **Step 3: Implement** `RunManager` (detect_target già esistente; una run attiva; buffer+replay; cancel = task.cancel).
- [ ] **Step 4: Run tests** → PASS; `pytest -q` verde.
- [ ] **Step 5: Commit** — `"feat(v2): web RunManager with single active run + event buffer"`.

---

### Task 5: App FastAPI + endpoint + upload sicuro

**Files:**
- Create: `lampo/web/app.py`
- Test: `tests/test_webui.py` (parte endpoint)

**Interfaces:**
- Consumes: `RunManager` (T4).
- Produces: `create_app(run_manager=None) -> FastAPI` con: `GET /` (pagina), `POST /api/run` (JSON target+opts → `{run_id}`; 409 se occupato), `POST /api/upload` (multipart → `{path}`, nome sanificato sotto la dir di upload), `GET /api/events/{run_id}` (SSE), `GET /api/report/{run_id}` (md/json), `POST /api/cancel/{run_id}`. `sanitize_upload_name(name) -> str` (basename, no traversal, no `-` iniziale).

- [ ] **Step 1: Write the failing test** (TestClient)

```python
c = TestClient(create_app())
rid = c.post("/api/run", json={"target": double_b64("flag{ui}"), "flag_format": r"flag\{[^}]+\}"}).json()["run_id"]
# attendi fine via /api/events o polling del report
assert "flag{ui}" in c.get(f"/api/report/{rid}").text
# upload ostile
assert sanitize_upload_name("-rf; ../../etc/passwd") .startswith(("rf", "_"))  # niente '/' né '-' iniziale
```

- [ ] **Step 2: Run it, verify it fails** → FAIL.
- [ ] **Step 3: Implement** `create_app`, gli endpoint, lo streaming SSE e `sanitize_upload_name` (Review Focus: 409, replay, upload ostile).
- [ ] **Step 4: Run tests** → PASS; `pytest -q` verde.
- [ ] **Step 5: Commit** — `"feat(v2): FastAPI endpoints + safe upload"`.

---

### Task 6: Frontend a pagina singola + launcher

**Files:**
- Create: `lampo/web/static/index.html`, `lampo/web/static/app.js`, `lampo/web/static/style.css`, `lampo/web/__main__.py`
- Modify: `pyproject.toml` (console script `lampo-web`, dipendenze)
- Test: `tests/test_webui.py` (parte statica/launcher)

**Interfaces:**
- Produces: pagina che chiama gli endpoint (`/api/run`, apre `EventSource` su `/api/events`, mostra log live + pannello flag + tabella provenienza + link report); `lampo/web/__main__.py` con `main()` che avvia uvicorn su `127.0.0.1:8900` (porta/`--no-open` da argomenti) e apre il browser.

- [ ] **Step 1: Write the failing test** — `GET /` ritorna HTML con gli ancoraggi chiave; `app.js` è servito e referenzia `/api/events`.

```python
c = TestClient(create_app())
body = c.get("/").text
assert "<form" in body.lower() and "lampo" in body.lower()
assert "/api/events" in c.get("/static/app.js").text
```

- [ ] **Step 2: Run it, verify it fails** → FAIL.
- [ ] **Step 3: Implement** i file statici (montati con `StaticFiles`), `__main__.py`, e lo script console. Il frontend vero (estetica/UX) è in gran parte manuale: il test fissa solo che sia servito e cablato.
- [ ] **Step 4: Run tests** → PASS; `pytest -q` verde. Smoke manuale: `python3 -m lampo.web` apre la pagina e risolve un blob crypto.
- [ ] **Step 5: Commit** — `"feat(v2): single-page frontend + web launcher"`.

---

## Note di esecuzione

- Installa `fastapi`, `uvicorn[standard]`, `httpx` (l'utente ha autorizzato l'installazione dei tool/dipendenze). Se l'ambiente è "externally managed" (PEP 668), usa un venv locale `.venv` o `--break-system-packages` secondo quanto già in uso.
- I test non avviano un vero server né tool pesanti: usano `TestClient` e un bersaglio **blob crypto** (risolto offline dal decoder) per run deterministiche.
- **Fase 2 (piano successivo):** le 4 unit (stego/forensics/encoding/binary-assistito), l'helper decoder condiviso, il riconoscimento dei nuovi tipi di file, e l'estensione di `KNOWN_CATEGORIES`. La UI le mostrerà senza modifiche.
