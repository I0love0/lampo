# lampo GUI v2 — HUD a sezioni + run selettiva — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Rifare la GUI web come HUD a schermo pieno, sezioni per categoria, con ogni unit selezionabile (lanci una, piu' d'una, o tutto in auto), identita' grafica di lampo. Backend: elenco unit + run selettiva.

**Architecture:** Due aggiunte al backend esistente — `GET /api/units` (metadati delle unit) e `units` opzionale in `POST /api/run` → il motore esegue solo le unit scelte (forzate, bypass `matches`), altrimenti auto. Il frontend diventa una HUD vanilla che carica le unit, le mostra a sezioni, e lancia auto/selezionati sugli endpoint esistenti (SSE invariato).

**Tech Stack:** Python 3.13, FastAPI/SSE (presenti); frontend vanilla HTML/CSS/JS; look con la skill frontend-design. Test via TestClient + FakeRunner.

**Spec:** `docs/superpowers/specs/2026-12-01-lampo-gui-hud-redesign-design.md`

## Global Constraints

- **Python 3.13**; riuso motore/RunManager/SSE; nessun cambio di contratto alle unit (solo due attributi di classe opzionali `label`/`description`).
- **Run selettiva forza** le unit scelte (le esegue anche se `matches` ritornerebbe None); selezione vuota = auto (tutte le applicabili, comportamento attuale).
- **Nessuna IA**; provenienza, flag-validation, annullamento invariati.
- Frontend **vanilla** (niente framework); **identita' lampo** (non il giallo di smile).

## Review Focus

- **units=[X]** → gira solo X (anche se `matches` sarebbe None) → Task 2.
- **nessun units** → tutte le applicabili (auto, come ora) → Task 2.
- **nome unit sconosciuto** in `units` → ignorato, nessun crash → Task 2.
- **`GET /api/units`** elenca tutte le unit con categoria → Task 1.
- **HUD** non blocca su run lunghe (SSE invariato) e resta responsive → Task 3 (verifica manuale + wiring testato).

---

### Task 1: Metadati unit + `GET /api/units` + registry.select

**Files:**
- Modify: `lampo/units/__init__.py` (BaseUnit `label`/`description`; `UnitRegistry.select`), le 8 unit (valorizzano `label`/`description`), `lampo/web/app.py` (endpoint)
- Test: `tests/test_webui.py`

**Interfaces:**
- Produces: `BaseUnit.label: str = ""`, `BaseUnit.description: str = ""`; `UnitRegistry.select(names) -> list[tuple[int, BaseUnit]]` (forza le unit coi nomi dati, cost asc); `GET /api/units` → `[{name, category, label, description, cost}]` ordinato per categoria.

- [ ] **Step 1: Write the failing test** (TestClient) — `GET /api/units` ritorna una lista che contiene `WebProbeUnit`, `DecoderChainUnit`, `StegoUnit`… ognuna con `category`; `registry.select(["DecoderChainUnit"])` ritorna una tupla con quella unit.
- [ ] **Step 2: Run it, verify it fails** → FAIL.
- [ ] **Step 3: Implement** gli attributi, `UnitRegistry.select`, l'endpoint; valorizza `label`/`description` sulle unit.
- [ ] **Step 4: Run tests** → PASS; `pytest -q` verde.
- [ ] **Step 5: Commit** — `"feat(gui): unit metadata + /api/units + registry.select"`.

---

### Task 2: Run selettiva (config + engine + RunManager + /api/run)

**Files:**
- Modify: `lampo/config.py` (`select_units`), `lampo/scheduler.py` (Engine usa select), `lampo/web/runner.py` (RunManager legge `opts["units"]`), `lampo/web/app.py` (`/api/run` passa `units`)
- Test: `tests/test_scheduler.py`, `tests/test_webui.py`

**Interfaces:**
- Consumes: `UnitRegistry.select` (T1).
- Produces: `RunConfig.select_units: list[str] | None = None`; `Engine.run` usa `registry.select(cfg.select_units)` se valorizzato, altrimenti `registry.applicable(ctx)`; `RunManager.start` mette `opts.get("units")` in `select_units`; `POST /api/run` accetta `units` nel payload.

- [ ] **Step 1: Write the failing test**

```python
# engine: con select_units gira solo quella unit, anche se matches None
cfg = RunConfig.for_level(Level.SOLVE, outdir=tmp, select_units=["Only"])
# reg con due unit, una con matches None -> ma selezionata -> gira
res = asyncio.run(Engine(reg, cfg).run(ctx)); assert "only" in RAN and "other" not in RAN
# api: POST /api/run {units:["DecoderChainUnit"]} su un blob -> report col flag
```

- [ ] **Step 2: Run it, verify it fails** → FAIL.
- [ ] **Step 3: Implement** `select_units`, il ramo nel motore, il passaggio in RunManager e nell'endpoint.
- [ ] **Step 4: Run tests** → PASS; `pytest -q` verde.
- [ ] **Step 5: Commit** — `"feat(gui): selective run by unit names"`.

---

### Task 3: Frontend HUD (identita' lampo)

**Files:**
- Modify: `lampo/web/static/index.html`, `lampo/web/static/app.js`, `lampo/web/static/style.css`
- Test: `tests/test_webui.py`

**Interfaces:**
- Consumes: `GET /api/units`, `POST /api/run` (con `units`), `GET /api/events`, `GET /api/report`, `POST /api/cancel`.
- Produces: HUD a schermo pieno: carica `/api/units`, costruisce **sezioni per categoria** con unit selezionabili; barra bersaglio + opzioni; **Avvia tutto** / **Avvia selezionati** / **Annulla**; log live (SSE), banner flag, tabella provenienza; palette/typo di lampo, stati animati. Realizzato con la skill **frontend-design**; prototipo mostrato nel browser.

- [ ] **Step 1: Write the failing test** — `GET /` ritorna HTML con i contenitori chiave (es. `id="sections"`, "Avvia selezionati"); `app.js` referenzia `/api/units` e `/api/run`.
- [ ] **Step 2: Run it, verify it fails** → FAIL.
- [ ] **Step 3: Implement** (skill frontend-design) i tre file statici; costruzione sezioni da `/api/units`, selezione, auto/selezionati, live, animazioni, identita' lampo.
- [ ] **Step 4: Run full suite** → verde. **Smoke manuale**: avvio `python3 -m lampo.web`, apro la HUD, lancio una unit selezionata (crypto) e verifico live+flag; screenshot per l'utente.
- [ ] **Step 5: Commit** — `"feat(gui): sectioned HUD with selective run"`.

---

## Note di esecuzione

- Il look e' in gran parte manuale: i test fissano wiring e selettivita', non l'estetica. Mostro un prototipo nel browser e itero con l'utente.
- Fase successiva possibile: form di opzioni per-unit; auto-submit dalla GUI.
