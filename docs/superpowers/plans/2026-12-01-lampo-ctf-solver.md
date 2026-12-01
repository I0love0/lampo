# lampo — Risolutore CTF CLI (v1) — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Un CLI deterministico che, dato un bersaglio (IP/URL/file/blob), risolve challenge CTF di categoria web/crypto/servizi lanciando i tool già installati, arriva al flag in fretta e documenta ogni passo con provenienza.

**Architecture:** Motore asincrono a "unit" (plugin per categoria) con scheduler a priorità/costo, pool di concorrenza limitato e uscita anticipata al primo flag *validato*. Ogni unit riceve un `Ctx` (bersaglio + contesto auth + store + runner + wordlist + flag-matcher) e produce `Finding` con provenienza, salvati in uno store SQLite per sessione. web/servizi sono guidati da ricette dichiarative; la crypto è codice Python offline. Nessuna IA visibile.

**Tech Stack:** Python 3.13, `asyncio`, `rich` (terminale), `sqlite3` (stdlib), subprocess; test con `pytest`/`pytest-asyncio`. Dipendenze crypto: `pycryptodome`, `gmpy2`.

**Spec:** `docs/superpowers/specs/2026-12-01-ctf-solver-cli-design.md`

## Global Constraints

- **Python 3.13**; package installabile via `pyproject.toml`, entry point console `lampo`.
- **Zero IA visibile**: nessun messaggio/output generato da modelli. `assist.py` è uno stub no-op spento di default, gated da env var, che **non stampa nulla**.
- **Provenienza obbligatoria**: ogni `Finding` porta `tool`, `command`, `output_ref`, `rationale`; ciò che non si trova resta **"non disponibile"**, mai inventato.
- **Validazione flag**: un flag è *validato* solo se la sua `source == TARGET` (output del bersaglio o loot), **mai** da un nostro input (wordlist, template nuclei, esempi sqlmap). Solo un flag validato innesca l'early-exit.
- **Default `--level solve`**; livelli `safe | solve | aggressive` regolano anche la concorrenza verso il bersaglio.
- **Wordlist auto-scoperte** da `/usr/share/seclists` e `/usr/share/wordlists`; nessun percorso fisso; `/home/poldo/wordlists` non esiste.
- **Non distruttivo**, solo il bersaglio dato; per un IP **pubblico** una conferma di una riga (no blocco rigido).
- Tool esterni presenti: `nmap, ffuf, feroxbuster, gobuster, nuclei, sqlmap, hydra, john, hashcat, nikto, whatweb, wpscan, nc, openssl`. **`searchsploit` assente** → CVE via `nuclei`.

## Review Focus

- **Stringa tipo-flag da nostro input** (payload di wordlist, esempio in template nuclei) non deve validare né fermare la run → test in Task 3 e Task 8.
- **Tool assente dal PATH** (es. `searchsploit`) → la unit degrada, scrive "non disponibile", non va in crash → test in Task 5 e Task 10.
- **Tool che va in timeout/si impianta** → ucciso, la run prosegue → test in Task 5 e Task 8.
- **Bersaglio con contesto di autenticazione** (`--cookie/--creds`) → il `Ctx` lo porta nei comandi della unit web → test in Task 11.
- **Nessun flag trovato** → report scritto comunque, categorie assenti = "non disponibile", exit code != 0 → test in Task 12 e Task 13.

---

### Task 1: Scaffold + configurazione + livelli

**Files:**
- Create: `pyproject.toml`, `lampo/__init__.py`, `lampo/config.py`
- Test: `tests/test_config.py`

**Interfaces:**
- Produces: `class Level(enum.Enum): SAFE, SOLVE, AGGRESSIVE`; `@dataclass RunConfig(level=Level.SOLVE, max_time: int|None=None, concurrency: int, flag_format: str=DEFAULT_FLAG_RE, outdir: Path, cookie, header, creds, port, path, url)`; `CONCURRENCY = {SAFE:4, SOLVE:8, AGGRESSIVE:16}`; `RunConfig.for_level(level, **over) -> RunConfig`.

- [ ] **Step 1: Write the failing test** — `tests/test_config.py`

```python
def test_default_level_is_solve():
    cfg = RunConfig.for_level(Level.SOLVE, outdir=Path("/tmp/x"))
    assert cfg.level is Level.SOLVE and cfg.concurrency == 8
def test_level_sets_concurrency():
    assert RunConfig.for_level(Level.SAFE, outdir=Path("/tmp/x")).concurrency == 4
```

- [ ] **Step 2: Run it, verify it fails** — `pytest tests/test_config.py -v` → FAIL (import error).
- [ ] **Step 3: Implement** `Level`, `RunConfig`, `for_level`, `DEFAULT_FLAG_RE` in `lampo/config.py`; `pyproject.toml` with deps (`rich`, `pytest`, `pytest-asyncio`, `pycryptodome`, `gmpy2`) and console entry `lampo = "lampo.cli:main"`.
- [ ] **Step 4: Run tests, verify pass** — `pytest tests/test_config.py -v` → PASS.
- [ ] **Step 5: Commit** — `git add -A && git commit -m "feat: scaffold + config/levels"`.

---

### Task 2: Store di provenienza (SQLite + loot)

**Files:**
- Create: `lampo/provenance.py`
- Test: `tests/test_provenance.py`

**Interfaces:**
- Produces: `@dataclass Finding(value, category, tool, command, output_ref, rationale, source, ts)`; `class Store(session_dir: Path)` with `save_output(name, data: bytes) -> str` (ritorna ref relativo in `loot/`), `add(f: Finding)`, `all() -> list[Finding]`, `by_category(cat) -> list[Finding]`.

- [ ] **Step 1: Write the failing test**

```python
def test_add_and_retrieve_finding(tmp_path):
    s = Store(tmp_path)
    ref = s.save_output("nmap.txt", b"80/tcp open")
    s.add(Finding("80/http","services","nmap","nmap -F t",ref,"porta aperta","TARGET",0))
    assert s.by_category("services")[0].command == "nmap -F t"
    assert (tmp_path/"loot"/ref.split("/")[-1]).exists() or (tmp_path/ref).exists()
```

- [ ] **Step 2: Run it, verify it fails** → FAIL.
- [ ] **Step 3: Implement** `Finding`, `Store` (crea `session.db` + `loot/`, tabella findings) in `lampo/provenance.py`.
- [ ] **Step 4: Run tests, verify pass.**
- [ ] **Step 5: Commit** — `"feat: provenance store"`.

---

### Task 3: Flag matcher + validazione

**Files:**
- Create: `lampo/flags.py`
- Test: `tests/test_flags.py`

**Interfaces:**
- Produces: `class FlagSource(str, Enum): TARGET="TARGET"; OUR_INPUT="OUR_INPUT"`; `@dataclass FlagCandidate(value, source, validated)`; `class FlagMatcher(pattern: str)` with `scan(text: str, source: FlagSource) -> list[FlagCandidate]` where `validated = (source is TARGET and regex matches)`.

- [ ] **Step 1: Write the failing test**

```python
M = FlagMatcher(r"flag\{[^}]+\}")
def test_flag_from_target_is_validated():
    c = M.scan("ok flag{abc} bye", FlagSource.TARGET)
    assert c[0].value == "flag{abc}" and c[0].validated
def test_same_flag_from_our_input_not_validated():
    assert M.scan("payload flag{abc}", FlagSource.OUR_INPUT)[0].validated is False
def test_no_match_returns_empty():
    assert M.scan("nothing here", FlagSource.TARGET) == []
```

- [ ] **Step 2: Run it, verify it fails** → FAIL.
- [ ] **Step 3: Implement** `FlagMatcher.scan` in `lampo/flags.py` (Review Focus: input-sourced match never `validated`).
- [ ] **Step 4: Run tests, verify pass.**
- [ ] **Step 5: Commit** — `"feat: flag matcher with source-based validation"`.

---

### Task 4: Indice wordlist

**Files:**
- Create: `lampo/wordlists.py`
- Test: `tests/test_wordlists.py`

**Interfaces:**
- Produces: `class WordlistIndex` with `classmethod discover(roots: list[Path]) -> WordlistIndex`, `get(purpose: str, tier: str="small") -> Path|None` for purposes `{"web_dirs","dns","passwords","usernames"}`, tier `small|medium|large`. Root inesistente ignorato.

- [ ] **Step 1: Write the failing test**

```python
def test_discover_ignores_missing_root_and_resolves(tmp_path):
    (tmp_path/"Discovery/Web-Content").mkdir(parents=True)
    (tmp_path/"Discovery/Web-Content/common.txt").write_text("admin\n")
    idx = WordlistIndex.discover([tmp_path, Path("/no/such/dir")])
    assert idx.get("web_dirs","small") is not None
```

- [ ] **Step 2: Run it, verify it fails** → FAIL.
- [ ] **Step 3: Implement** `WordlistIndex` (mappa purpose→candidati per SecLists/`/usr/share/wordlists`, sceglie per tier, salta root assenti) in `lampo/wordlists.py`.
- [ ] **Step 4: Run tests, verify pass.**
- [ ] **Step 5: Commit** — `"feat: wordlist auto-index"`.

---

### Task 5: Tool runner (async + timeout + cache + tool mancante)

**Files:**
- Create: `lampo/runner.py`
- Test: `tests/test_runner.py`

**Interfaces:**
- Produces: `@dataclass ToolResult(cmd, returncode, stdout, stderr, duration, timed_out, missing)`; `class ToolRunner(cache: dict|None)` with `async run(cmd: list[str], timeout: float) -> ToolResult`; `which(tool) -> str|None`. `missing=True` se il binario non è nel PATH (returncode!=0, nessun crash).

- [ ] **Step 1: Write the failing test** (`pytest-asyncio`)

```python
async def test_run_captures_stdout():
    r = await ToolRunner().run(["echo","hi"], timeout=5)
    assert r.returncode == 0 and "hi" in r.stdout
async def test_timeout_kills():
    r = await ToolRunner().run(["sleep","5"], timeout=0.3)
    assert r.timed_out
async def test_missing_binary_is_not_crash():
    r = await ToolRunner().run(["definitely_not_a_tool_xyz"], timeout=5)
    assert r.missing and r.returncode != 0
async def test_cache_hits_second_call():
    rn = ToolRunner(cache={}); a = await rn.run(["echo","x"],5); b = await rn.run(["echo","x"],5)
    assert b is a or b.stdout == a.stdout
```

- [ ] **Step 2: Run it, verify it fails** → FAIL.
- [ ] **Step 3: Implement** `ToolRunner.run` with `asyncio.create_subprocess_exec`, timeout+kill, cache keyed by tuple(cmd), `which()` guard (Review Focus: missing/timeout).
- [ ] **Step 4: Run tests, verify pass.**
- [ ] **Step 5: Commit** — `"feat: async tool runner with timeout/cache"`.

---

### Task 6: Base unit + registry

**Files:**
- Create: `lampo/units/__init__.py`
- Test: `tests/test_units_base.py`

**Interfaces:**
- Produces: `class BaseUnit` with class attrs `category: str`, `cost: int`, methods `matches(ctx) -> int|None` (priorità o None), `async run(ctx) -> list[Finding]`; `class UnitRegistry` with `register(cls)`, `discover()` (importa `lampo.units.*`), `applicable(ctx) -> list[tuple[int,BaseUnit]]` ordinati per `(priority desc, cost asc)`.

- [ ] **Step 1: Write the failing test**

```python
def test_registry_orders_by_priority_then_cost():
    reg = UnitRegistry()
    class A(BaseUnit): category="web"; cost=1
    # matches high priority, run returns one Finding...
    reg.register(A)
    assert reg.applicable(fake_ctx())[0][1].__class__ is A
```

- [ ] **Step 2: Run it, verify it fails** → FAIL.
- [ ] **Step 3: Implement** `BaseUnit`, `UnitRegistry` in `lampo/units/__init__.py`.
- [ ] **Step 4: Run tests, verify pass.**
- [ ] **Step 5: Commit** — `"feat: unit base + registry"`.

---

### Task 7: Rilevazione bersaglio + Ctx

**Files:**
- Create: `lampo/context.py`, `lampo/detect.py`
- Test: `tests/test_detect.py`

**Interfaces:**
- Consumes: `RunConfig` (T1), `Store` (T2), `ToolRunner` (T5), `WordlistIndex` (T4), `FlagMatcher` (T3).
- Produces: `class TargetKind(Enum): IP, HOST, URL, FILE, BLOB`; `@dataclass Target(raw, kind, file_kind: str|None)`; `detect_target(raw: str) -> Target` (path esistente→FILE+sniff; URL→URL; IP/host→IP/HOST; altrimenti→BLOB); `detect_file_kind(path) -> "PEM"|"HASH"|"B64"|"ARCHIVE"|"UNKNOWN"`; `@dataclass Ctx(target, config, store, runner, wordlists, flags)`.

- [ ] **Step 1: Write the failing test**

```python
def test_detect_ip_url_blob(tmp_path):
    assert detect_target("10.0.0.1").kind is TargetKind.IP
    assert detect_target("http://h/x").kind is TargetKind.URL
    assert detect_target("aGVsbG8=").kind is TargetKind.BLOB
def test_detect_pem_file(tmp_path):
    p = tmp_path/"k.pem"; p.write_text("-----BEGIN PUBLIC KEY-----\n")
    t = detect_target(str(p)); assert t.kind is TargetKind.FILE and t.file_kind == "PEM"
```

- [ ] **Step 2: Run it, verify it fails** → FAIL.
- [ ] **Step 3: Implement** `detect_target`, `detect_file_kind` in `lampo/detect.py`; `Ctx`, `Target`, `TargetKind` in `lampo/context.py`.
- [ ] **Step 4: Run tests, verify pass.**
- [ ] **Step 5: Commit** — `"feat: target detection + Ctx"`.

---

### Task 8: Scheduler/engine (concorrenza, priorità, early-exit, max-time)

**Files:**
- Create: `lampo/scheduler.py`
- Test: `tests/test_scheduler.py`

**Interfaces:**
- Consumes: `UnitRegistry` (T6), `Ctx` (T7), `Store` (T2), `FlagMatcher` (T3).
- Produces: `@dataclass RunResult(findings, flag: str|None, stopped_early: bool)`; `class Engine(registry, config)` with `async run(ctx) -> RunResult`: ordina le unit applicabili, le esegue con `asyncio.Semaphore(config.concurrency)`, aggiunge i `Finding` allo store; quando un `Finding` porta un flag **validato**, imposta un evento che **impedisce l'avvio** di nuove unit costose (cost>=3) e ritorna; rispetta `config.max_time` (deadline → ferma e ritorna il meglio-finora).

- [ ] **Step 1: Write the failing test** (unit finte, nessun tool reale)

```python
async def test_validated_flag_stops_pending_costly_units():
    # unit cheap valida un flag; unit costosa (cost=5, lenta) NON deve partire
    res = await Engine(reg, cfg).run(ctx)
    assert res.flag == "flag{x}" and res.stopped_early and "costly" not in ran_units
async def test_max_time_cuts_off():
    res = await Engine(reg, RunConfig.for_level(Level.SOLVE, max_time=0, outdir=...)).run(ctx)
    assert res.flag is None
async def test_input_sourced_flag_does_not_stop():
    # una unit emette un Finding con source OUR_INPUT: niente early-exit
    assert (await Engine(reg, cfg).run(ctx)).stopped_early is False
```

- [ ] **Step 2: Run it, verify it fails** → FAIL.
- [ ] **Step 3: Implement** `Engine.run` (semaforo, ordinamento, evento di stop su flag validato con cancellazione cooperativa del lavoro costoso, deadline) in `lampo/scheduler.py` (Review Focus: input-sourced flag + timeout).
- [ ] **Step 4: Run tests, verify pass.**
- [ ] **Step 5: Commit** — `"feat: concurrency engine with validated early-exit"`.

---

### Task 9: Unit crypto — catena di decoder (offline, reale)

**Files:**
- Create: `lampo/units/crypto_decoders.py`
- Test: `tests/test_crypto_decoders.py`

**Interfaces:**
- Consumes: `BaseUnit` (T6), `Ctx` (T7), `FlagMatcher` (T3).
- Produces: `class DecoderChainUnit(BaseUnit)` (`category="crypto"`, `cost=1`); `matches` → priorità alta se `target.kind in {BLOB, FILE(B64/HASH/UNKNOWN)}`; `run` applica iterativamente base64/base32/base16/hex/rot13/url-decode finché esce un flag o non c'è progresso; emette `Finding(source=TARGET, tool="decoder-chain", command="<catena>")`.

- [ ] **Step 1: Write the failing test**

```python
async def test_double_base64_flag():
    blob = b64(b64(b"flag{abc}"))   # "ZmxhZ3thYmN9" poi ri-encodato
    ctx = ctx_with_blob(blob, flagfmt=r"flag\{[^}]+\}")
    fs = await DecoderChainUnit().run(ctx)
    assert any(f.value == "flag{abc}" and f.source == "TARGET" for f in fs)
```

- [ ] **Step 2: Run it, verify it fails** → FAIL.
- [ ] **Step 3: Implement** `DecoderChainUnit` in `lampo/units/crypto_decoders.py` (loop con rilevazione progresso, stop su flag).
- [ ] **Step 4: Run tests, verify pass.**
- [ ] **Step 5: Commit** — `"feat: crypto decoder-chain unit"`.

---

### Task 10: Ricette + unit Servizi (nmap due fasi, su fixture)

**Files:**
- Create: `lampo/recipes.py`, `lampo/recipes/services.toml`, `lampo/units/services_scan.py`
- Test: `tests/test_services.py`

**Interfaces:**
- Consumes: `BaseUnit` (T6), `Ctx` (T7), `ToolRunner` (T5).
- Produces: `load_recipes(dir) -> dict`; `class ServiceScanUnit(BaseUnit)` (`category="services"`, `cost=2`); `matches` se `kind in {IP,HOST}`; `run` costruisce il comando **nmap veloce** (`-T4 -F --open -sV`) poi, in background, **completo** (`-p- -sV`), parse porte→servizi in `Finding`; scansiona l'output con il flag-matcher (`source=TARGET`). Tool assente → `Finding` "nmap non disponibile".

- [ ] **Step 1: Write the failing test** (runner finto che ritorna output nmap registrato)

```python
async def test_parses_ports_from_fixture():
    runner = FakeRunner({("nmap",...): NMAP_FIXTURE})
    fs = await ServiceScanUnit().run(ctx_ip("10.0.0.1", runner))
    assert any(f.value.startswith("80/") and f.category=="services" for f in fs)
async def test_nmap_missing_reports_unavailable():
    fs = await ServiceScanUnit().run(ctx_ip("10.0.0.1", FakeRunner(missing=True)))
    assert any("non disponibile" in f.rationale for f in fs)
```

- [ ] **Step 2: Run it, verify it fails** → FAIL.
- [ ] **Step 3: Implement** `recipes.py` (TOML→comandi) + `ServiceScanUnit` (due fasi, parse, flag-scan, degrade). `services.toml` mappa servizio→enum.
- [ ] **Step 4: Run tests, verify pass.**
- [ ] **Step 5: Commit** — `"feat: recipes loader + services unit (nmap two-phase)"`.

---

### Task 11: Unit Web (probe + content discovery + nuclei, su fixture, con contesto auth)

**Files:**
- Create: `lampo/recipes/web.toml`, `lampo/units/web_probe.py`
- Test: `tests/test_web.py`

**Interfaces:**
- Consumes: `BaseUnit` (T6), `Ctx` (T7), `ToolRunner` (T5), `WordlistIndex` (T4), `load_recipes` (T10).
- Produces: `class WebProbeUnit(BaseUnit)` (`category="web"`, `cost=2`); `matches` se `kind is URL` o servizio http da T10; `run` lancia `whatweb` → content discovery (`feroxbuster/ffuf` con wordlist tiered da T4) → `nuclei`; i comandi includono `--cookie/--header` da `ctx.config` quando presenti; scansiona gli output per flag (`source=TARGET`).

- [ ] **Step 1: Write the failing test**

```python
async def test_discovers_path_and_uses_cookie():
    runner = FakeRunner({("feroxbuster",...): FEROX_FIXTURE})
    ctx = ctx_url("http://h/", runner, cookie="SESS=1")
    fs = await WebProbeUnit().run(ctx)
    assert any(f.value == "/admin" for f in fs)
    assert "SESS=1" in runner.last_cmd_str()   # il cookie è passato al tool
```

- [ ] **Step 2: Run it, verify it fails** → FAIL.
- [ ] **Step 3: Implement** `WebProbeUnit` + `web.toml` (Review Focus: contesto auth nei comandi).
- [ ] **Step 4: Run tests, verify pass.**
- [ ] **Step 5: Commit** — `"feat: web unit with auth context"`.

---

### Task 12: Reporter (terminale + report.md/json)

**Files:**
- Create: `lampo/report.py`
- Test: `tests/test_report.py`

**Interfaces:**
- Consumes: `Store` (T2), `RunResult` (T8).
- Produces: `class Reporter` with `write(store, result, outdir) -> dict[str,Path]` (scrive `report.md` + `report.json`); `render_live(finding)` (stampa concisa con `rich`). Categorie senza finding → riga "non disponibile". Nessun flag → report comunque scritto, con sezione "flag: non disponibile".

- [ ] **Step 1: Write the failing test**

```python
def test_report_has_provenance_and_handles_no_flag(tmp_path):
    paths = Reporter().write(store_with_one_web_finding(), RunResult([], None, False), tmp_path)
    md = paths["md"].read_text()
    assert "comando" in md.lower() and "non disponibile" in md.lower()
    assert paths["json"].exists()
```

- [ ] **Step 2: Run it, verify it fails** → FAIL.
- [ ] **Step 3: Implement** `Reporter` in `lampo/report.py` (Review Focus: nessun flag → report onesto).
- [ ] **Step 4: Run tests, verify pass.**
- [ ] **Step 5: Commit** — `"feat: reporter md/json + live terminal"`.

---

### Task 13: Seam AI muto + CLI end-to-end

**Files:**
- Create: `lampo/assist.py`, `lampo/cli.py`
- Test: `tests/test_cli_e2e.py`

**Interfaces:**
- Consumes: tutto il resto.
- Produces: `def rank(findings, env=os.environ) -> list[Finding]` in `assist.py` — default **identità**, non stampa nulla; attivo solo se `LAMPO_ASSIST=1` (e anche allora riordina soltanto, non filtra). `def main(argv=None) -> int` in `cli.py`: parse args (`--level`, `--max-time`, `--cookie/--header/--creds/--port/--path/--url`, `--flag-format`, `-o`, `--resume`), costruisce `RunConfig`+`Ctx`, `discover()` unit, `Engine.run`, `Reporter.write`, stampa il flag se trovato; exit 0 con flag, 2 senza.

- [ ] **Step 1: Write the failing test**

```python
def test_e2e_crypto_blob_solves(tmp_path, capsys):
    blob = double_b64("flag{e2e}")
    rc = main([blob, "-o", str(tmp_path), "--flag-format", r"flag\{[^}]+\}"])
    out = capsys.readouterr().out
    assert rc == 0 and "flag{e2e}" in out
    assert "LAMPO_ASSIST" not in out  # nessuna traccia IA
def test_e2e_no_flag_exits_nonzero(tmp_path):
    assert main(["zzzz-nothing", "-o", str(tmp_path)]) == 2
```

- [ ] **Step 2: Run it, verify it fails** → FAIL.
- [ ] **Step 3: Implement** `assist.rank` (no-op muto) e `cli.main` (wiring completo).
- [ ] **Step 4: Run full suite** — `pytest -q` → tutto verde.
- [ ] **Step 5: Commit** — `"feat: silent assist seam + CLI end-to-end"`.

---

## Note di esecuzione

- Le unit costose reali (nuclei/feroxbuster/hydra con wordlist grandi) **non** si lanciano nei test: si testano costruzione-comando e parsing su output registrato (`FakeRunner`). Solo crypto ed echo/sleep girano davvero.
- Piani successivi (fuori da questo v1): suite RSA completa (`gmpy2`, attacchi Fermat/ROCA/common-factor), sqlmap/hydra risolutivi a livello `solve`, enum servizi estesa, auto-submit CTFd/rCTF, eventuale web UI (il seam è pronto).
