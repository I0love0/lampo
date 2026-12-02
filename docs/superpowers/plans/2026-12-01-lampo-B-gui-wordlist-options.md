# lampo B — opzioni wordlist/tier dalla GUI (globali per-run) — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Rendere pilotabili dalla GUI (e minimamente dalla CLI) le leve wordlist della Fase A — un tier globale per-run e, per-run, override dei ruoli + cartelle extra — senza opzioni per-unit.

**Architecture:** Si aggiunge un knob `tier` a `RunConfig` (con `wl_tier()` che centralizza la regola oggi inline nelle unit) e le unit lo leggono. `WordlistIndex.from_config` accetta `extra_overrides`. Il web layer espone `GET /api/wordlists` e accetta `tier`/`wordlists`/`wordlist_dirs` in `/api/run`, che `RunManager.start` inoltra all'indice e alla config. La GUI aggiunge un selettore tier e un pannello Wordlist.

**Tech Stack:** Python 3.13, FastAPI (già in uso), JS vanilla. Nessuna dipendenza nuova. Test: pytest + FastAPI TestClient + FakeRunner + dir fixture.

**Spec:** `docs/superpowers/specs/2026-12-01-lampo-B-gui-wordlist-options-design.md`

## Global Constraints

- **Python 3.13**; **nessuna dipendenza nuova**; JS senza build.
- **Percorsi inesistenti (override/dir/tier) ignorati** → nessun crash, fallback al comportamento Fase A.
- **Provenienza invariata**: ogni comando porta il path della lista usata.
- **Flag validato solo da TARGET**; opzioni globali, **nessuna** opzione per-unit.
- Default invariato: senza tier scelto (`auto`/None) il livello decide come prima.

## Review Focus

- **`tier` assente/`auto`/None** → comportamento invariato (decide il livello) → Task 1.
- **`tier` non valido** (es. `"huge"`) → `wl_tier()` ripiega sul default di livello, nessun crash → Task 1.
- **`extra_overrides` con file inesistente** → ignorato, `get()` ripiega sul candidato automatico → Task 2.
- **`/api/wordlists` senza SecLists** (ruoli non risolti) → ritorna ruoli con `file=null`, nessun crash → Task 3.
- **`wordlist_dirs` con dir inesistente dalla API** → filtrata da `from_config`, nessun crash → Task 3.

---

### Task 1: knob `tier` (RunConfig + unit + CLI)

**Files:**
- Modify: `lampo/config.py`, `lampo/units/web_probe.py`, `lampo/units/web_exploit.py`, `lampo/cli.py`
- Test: `tests/test_config.py` (o esistente), `tests/test_web_exploit.py`, `tests/test_cli_submit.py`

**Interfaces:**
- Produces: `RunConfig.tier: str | None = None`; `RunConfig.wl_tier() -> str` (ritorna `tier` se in `{small,medium,large}`, altrimenti `"large"` se `level is AGGRESSIVE` else `"small"`). `WebProbeUnit` usa `get("web_dirs", ctx.config.wl_tier())`; `WebExploitUnit._cred_lists` usa `tier = ctx.config.wl_tier()`. CLI: `--tier {small,medium,large}` → `RunConfig.for_level(..., tier=ns.tier)`.

- [ ] **Step 1: Write the failing tests**

```python
# test_config.py
def test_wl_tier_override_and_fallback():
    c = RunConfig.for_level(Level.SOLVE, outdir=Path("x"))
    assert c.wl_tier() == "small"
    assert RunConfig.for_level(Level.AGGRESSIVE, outdir=Path("x")).wl_tier() == "large"
    assert RunConfig.for_level(Level.SOLVE, outdir=Path("x"), tier="large").wl_tier() == "large"
    assert RunConfig.for_level(Level.SOLVE, outdir=Path("x"), tier="huge").wl_tier() == "small"  # non valido -> fallback
```

```python
# test_web_exploit.py — le unit passano wl_tier() a get(): un indice che registra il tier.
class _RecIndex:
    def __init__(self): self.seen = {}
    def get(self, role, tier="small"): self.seen[role] = tier; return None

def test_web_probe_uses_config_tier(tmp_path):
    from conftest import FakeRunner
    idx = _RecIndex()
    cfg = RunConfig.for_level(Level.SOLVE, outdir=tmp_path, flag_format=r"flag\{[^}]+\}",
                              url="http://h/", tier="medium")
    ctx = Ctx(Target("http://h/", TargetKind.URL), cfg, Store(tmp_path),
              FakeRunner({"whatweb": "", "curl": ""}), idx, FlagMatcher(r"flag\{[^}]+\}"))
    asyncio.run(WebProbeUnit().run(ctx))
    assert idx.seen.get("web_dirs") == "medium"

def test_cred_lists_uses_config_tier(tmp_path):
    from conftest import FakeRunner
    idx = _RecIndex()
    # tier esplicito vince sul 'large' che AGGRESSIVE darebbe
    cfg = RunConfig.for_level(Level.AGGRESSIVE, outdir=tmp_path, flag_format=r"flag\{[^}]+\}", tier="small")
    ctx = Ctx(Target("10.0.0.1", TargetKind.IP), cfg, Store(tmp_path), FakeRunner(), idx,
              FlagMatcher(r"flag\{[^}]+\}"))
    WebExploitUnit()._cred_lists(ctx, None)
    assert idx.seen.get("passwords") == "small"
```
(Nota: `WebProbeUnit` va importata nel modulo di test; `_RecIndex.get` ritorna None così l'unità salta i comandi ma il tier richiesto resta registrato.)

- [ ] **Step 2: Run, verify FAIL** (`wl_tier`/`tier` non esistono).
- [ ] **Step 3: Implement** campo `tier` + `wl_tier()`; sostituisci gli inline nelle due unit; aggiungi `--tier` alla CLI.
- [ ] **Step 4: Run** → PASS; `pytest -q` verde.
- [ ] **Step 5: Commit** — `"feat(B): global tier knob (RunConfig.wl_tier + units + --tier)"`.

---

### Task 2: `WordlistIndex.from_config(extra_overrides=...)`

**Files:**
- Modify: `lampo/wordlists.py`
- Test: `tests/test_wordlists.py`

**Interfaces:**
- Produces: `from_config(extra_dirs=None, config_path=None, extra_overrides=None)`; `extra_overrides: dict[str,str]|None` applicato dopo il toml (vince), valori non-stringa ignorati.

- [ ] **Step 1: Write the failing test**

```python
def test_from_config_extra_overrides_win(tmp_path):
    custom = tmp_path / "c.txt"; custom.write_text("x\n")
    cfg = tmp_path / "wl.toml"
    cfg.write_text(f'[roles]\npasswords = "{tmp_path/"toml.txt"}"\n')
    (tmp_path / "toml.txt").write_text("y\n")
    idx = WordlistIndex.from_config(config_path=cfg, extra_overrides={"passwords": str(custom), "bad": 7})
    assert str(idx.get("passwords", "small")) == str(custom)  # extra_overrides vince sul toml
    assert "bad" not in idx.overrides
```

- [ ] **Step 2: Run, verify FAIL** (`extra_overrides` non esiste).
- [ ] **Step 3: Implement** il parametro e l'applicazione post-toml con filtro `isinstance(v,str)`.
- [ ] **Step 4: Run** → PASS; `pytest -q` verde.
- [ ] **Step 5: Commit** — `"feat(B): from_config extra_overrides (per-run role overrides)"`.

---

### Task 3: web API — `/api/wordlists` + wiring opzioni run

**Files:**
- Modify: `lampo/web/app.py`, `lampo/web/runner.py`
- Test: `tests/test_webui.py` (o esistente dei test web) con FastAPI TestClient

**Interfaces:**
- Consumes: `from_config(extra_dirs, extra_overrides)` (T2), `RunConfig.tier` (T1).
- Produces: `_RUN_OPT_KEYS` += `("tier","wordlists","wordlist_dirs")`; `GET /api/wordlists` → `[{"role":r,"file":str|None,"tiers":[t,…]}]`; `RunManager.start` legge `tier`/`wordlists`/`wordlist_dirs` e costruisce indice + config di conseguenza.

- [ ] **Step 1: Write the failing tests**

```python
def test_api_wordlists_lists_roles(tmp_path):
    client = TestClient(create_app(base_outdir=tmp_path))
    data = client.get("/api/wordlists").json()
    roles = {d["role"] for d in data}
    assert "web_dirs" in roles and "passwords" in roles
    for d in data:
        assert "file" in d and "tiers" in d  # file puo' essere None se SecLists assente

def test_api_run_accepts_wordlist_opts(tmp_path):
    client = TestClient(create_app(base_outdir=tmp_path))
    blob = _double_b64("flag{wl}")  # helper esistente o inline
    r = client.post("/api/run", json={"target": blob, "flag_format": r"flag\{[^}]+\}",
                                      "tier": "small", "wordlists": {}, "wordlist_dirs": [str(tmp_path)]})
    assert r.status_code == 200 and "run_id" in r.json()
```

- [ ] **Step 2: Run, verify FAIL** (404 su `/api/wordlists`; opzioni ignorate/errore).
- [ ] **Step 3: Implement** endpoint, chiavi opt, e `RunManager.start` (indice con extra_dirs/extra_overrides + `tier` in config).
- [ ] **Step 4: Run** → PASS; `pytest -q` verde.
- [ ] **Step 5: Commit** — `"feat(B): /api/wordlists + run accepts tier/wordlists/wordlist_dirs"`.

---

### Task 4: GUI — selettore tier + pannello Wordlist

**Files:**
- Modify: `lampo/web/static/index.html`, `lampo/web/static/app.js`, `lampo/web/static/style.css`
- Test: `tests/test_webui.py` (asserzioni sull'HTML/JS serviti)

**Interfaces:**
- Consumes: `/api/wordlists` (T3), chiavi run `tier`/`wordlists`/`wordlist_dirs` (T3).
- Produces: `<select id="tier">` (auto/small/medium/large) in barra; pannello `#wordlists` nella colonna laterale (ruolo → file + override + "aggiungi cartella"); `collectOpts()` aggiunge le tre chiavi; `loadWordlists()` popola il pannello.

- [ ] **Step 1: Write the failing test**

```python
def test_index_and_app_have_wordlist_controls(tmp_path):
    client = TestClient(create_app(base_outdir=tmp_path))
    html = client.get("/").text
    assert 'id="tier"' in html
    assert 'id="wordlists"' in html
    app_js = client.get("/static/app.js").text
    assert "/api/wordlists" in app_js
```

- [ ] **Step 2: Run, verify FAIL** (controlli assenti).
- [ ] **Step 3: Implement** HTML (select + pannello), JS (`loadWordlists`, `collectOpts`), CSS coerente con la palette settoriale.
- [ ] **Step 4: Run** → PASS; `pytest -q` verde.
- [ ] **Step 5: Commit** — `"feat(B): GUI tier selector + wordlist panel"`.

---

## Note di esecuzione

- Smoke manuale facoltativo: `python3 -m lampo.web`, verificare che il pannello Wordlist elenchi i ruoli e che una run con tier=large usi la lista grande (visibile nel log `$ …`).
- Fase successiva possibile: opzioni per-unit (granularità B), Burp (C), handoff tool (D).
