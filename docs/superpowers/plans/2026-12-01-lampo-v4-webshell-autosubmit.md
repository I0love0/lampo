# lampo Fase 4 — upload→webshell + auto-submit — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Due aggiunte: la `WebExploitUnit` (gia' gated da solve) carica una webshell dove c'e' un upload non filtrato, la esegue e legge il flag; e, dopo una run con flag validato, un modulo CLI invia il flag a CTFd/rCTF solo se l'utente ha fornito la config.

**Architecture:** La webshell e' un nuovo metodo di `WebExploitUnit` (stesso gating/safety). L'auto-submit agisce sul risultato finale (un flag), quindi e' un modulo `submit.py` con trasporto HTTP iniettabile, chiamato da `cli.main` dopo `Engine.run` solo se `config.platform` e' impostato. Il token non viene mai loggato.

**Tech Stack:** Python 3.13; `curl` (presente) per upload/exec; `urllib`/`httpx` per il submit; `html.parser` (stdlib). Test via FakeRunner + trasporto HTTP finto (nessun traffico reale).

**Spec:** `docs/superpowers/specs/2026-12-01-lampo-v4-webshell-autosubmit-design.md`

## Global Constraints

- **Python 3.13**; riuso motore/unit; webshell dentro `WebExploitUnit` (gating `safe`-off invariato).
- **webshell non distruttiva**: solo lettura del flag (`id`, `cat /flag.txt`, `cat flag.txt`, `find`), mai cancellazioni; solo `ctx.target`.
- **auto-submit opt-in**: parte **solo** se `config.platform` + `submit_url` presenti; invia **solo** un flag validato (source TARGET); il **token non compare** in report/log/finding.
- **Tool/condizioni mancanti** → nessun crash (upload fallito → niente finding; submit senza config → stato "disabled").

## Review Focus

- **webshell a `safe`** → non parte (gia' coperto da `matches`); a `solve`+ si.
- **Upload senza form file / risposta senza path** → nessun crash, nessun finding → Task 1/2.
- **Auto-submit senza config** → nessun invio (stato "disabled") → Task 3.
- **Token mai loggato** → il finding/report dell'esito submit non contiene il token → Task 4.
- **Esito submit** (correct/incorrect/already_solved) interpretato giusto per CTFd e rCTF → Task 3.

---

### Task 1: Parser del form di upload

**Files:**
- Modify: `lampo/units/web_exploit.py`
- Test: `tests/test_web_exploit.py`

**Interfaces:**
- Produces: `_parse_upload_form(html) -> dict | None` → `{"action","file_field"}`; `None` se non c'e' un `<input type="file">`.

- [ ] **Step 1: Write the failing test** — form con `enctype=multipart` + `<input type=file name=file>` → `{action, file_field="file"}`; HTML senza file input → `None`.
- [ ] **Step 2: Run it, verify it fails** → FAIL.
- [ ] **Step 3: Implement** `_parse_upload_form` (HTMLParser, primo form con input type=file).
- [ ] **Step 4: Run tests** → PASS; `pytest -q` verde.
- [ ] **Step 5: Commit** — `"feat(v4): upload form parser"`.

---

### Task 2: upload→webshell→RCE

**Files:**
- Modify: `lampo/units/web_exploit.py`
- Test: `tests/test_web_exploit.py`

**Interfaces:**
- Consumes: `_parse_upload_form` (T1), ToolRunner, `harvest_flags`.
- Produces: `WebExploitUnit._upload_webshell(ctx)` chiamato da `run`: scrive una webshell PHP nel loot, `curl -F "<file_field>=@<shell>"` sull'action, estrae il path caricato dalla risposta (regex `/…\.(php|phtml|php5)`), poi `curl "<shellurl>?cmd=<c>"` per i comandi di lettura flag; `harvest_flags` sull'output. Upload/estrazione fallita → `[]`.

- [ ] **Step 1: Write the failing test**

```python
upload_html = '<form action="/index.php" method="post" enctype="multipart/form-data"><input type="file" name="file"></form>'
runner = FakeRunner(
    outputs={"curl": upload_html},
    match={"-F ": "Upload ok <a href='/uploads/abc/shell.php'>vai</a>", "cmd=": "uid=33(www-data)\nflag{rce}"},
)
fs = run WebExploitUnit (level solve, url)
assert any(f.value == "flag{rce}" for f in fs)
```

- [ ] **Step 2: Run it, verify it fails** → FAIL.
- [ ] **Step 3: Implement** `_upload_webshell` + chiamata in `run`.
- [ ] **Step 4: Run tests** → PASS; `pytest -q` verde.
- [ ] **Step 5: Commit** — `"feat(v4): upload-to-webshell RCE"`.

---

### Task 3: Modulo submit (CTFd/rCTF) + campi config

**Files:**
- Create: `lampo/submit.py`
- Modify: `lampo/config.py` (campi `platform/submit_url/challenge_id/submit_token`)
- Test: `tests/test_submit.py`

**Interfaces:**
- Produces: campi `RunConfig` (default None); `@dataclass SubmitResult(status, detail)`; `submit_flag(config, flag, http=None) -> SubmitResult`. `http(method,url,headers,json)->dict` iniettabile. CTFd: `POST {url}/api/v1/challenges/attempt` (`data.status`); rCTF: `POST {url}/api/v1/challs/{id}/submit` (`kind`→correct/incorrect/already_solved). Senza config → `status="disabled"`. Nessun token in `SubmitResult`.

- [ ] **Step 1: Write the failing test**

```python
def test_submit_disabled_without_config(tmp_path):
    cfg = RunConfig.for_level(Level.SOLVE, outdir=tmp_path)
    assert submit_flag(cfg, "flag{x}").status == "disabled"

def test_submit_ctfd_correct(tmp_path):
    cfg = RunConfig.for_level(Level.SOLVE, outdir=tmp_path, platform="ctfd", submit_url="http://c", challenge_id="5", submit_token="tok")
    seen = {}
    def http(method, url, headers, json): seen.update(url=url, json=json, headers=headers); return {"data":{"status":"correct"}}
    r = submit_flag(cfg, "flag{x}", http=http)
    assert r.status == "correct" and "challenges/attempt" in seen["url"] and seen["json"]["submission"] == "flag{x}"
    assert "tok" not in r.detail  # token mai nell'esito
```

- [ ] **Step 2: Run it, verify it fails** → FAIL.
- [ ] **Step 3: Implement** i campi config, `SubmitResult`, `submit_flag` (CTFd + rCTF, trasporto di default stdlib).
- [ ] **Step 4: Run tests** → PASS; `pytest -q` verde.
- [ ] **Step 5: Commit** — `"feat(v4): submit module (CTFd/rCTF)"`.

---

### Task 4: Flag CLI + wiring post-run

**Files:**
- Modify: `lampo/cli.py`
- Test: `tests/test_cli_submit.py`

**Interfaces:**
- Consumes: `submit_flag` (T3).
- Produces: flag CLI `--platform/--submit-url/--challenge-id/--submit-token` → in `RunConfig`; dopo `Engine.run`, se `result.flag` e `cfg.platform`, chiama `submit_flag(cfg, result.flag)` e stampa l'esito (senza token).

- [ ] **Step 1: Write the failing test** (monkeypatch del submit)

```python
def test_cli_submits_validated_flag(tmp_path, monkeypatch):
    import lampo.cli as cli
    class R: status="correct"; detail="ok"
    calls=[]
    monkeypatch.setattr(cli, "submit_flag", lambda cfg, flag, **k: calls.append((cfg.platform, flag)) or R())
    rc = cli.main([double_b64("flag{sub}"), "-o", str(tmp_path), "--flag-format", r"flag\{[^}]+\}",
                   "--platform","ctfd","--submit-url","http://c","--challenge-id","1","--submit-token","t"])
    assert rc == 0 and ("ctfd","flag{sub}") in calls
```

- [ ] **Step 2: Run it, verify it fails** → FAIL.
- [ ] **Step 3: Implement** gli argomenti e il wiring in `cli.main`.
- [ ] **Step 4: Run full suite** → verde. Smoke manuale: `lampo <blob> --platform ctfd --submit-url ... --challenge-id ... --submit-token ...`.
- [ ] **Step 5: Commit** — `"feat(v4): CLI auto-submit wiring"`.

---

## Note di esecuzione

- I test non toccano bersagli reali ne' piattaforme: webshell via FakeRunner, submit via `http` iniettato.
- Il token resta solo negli argomenti CLI dell'utente: non va in finding, report o log.
- Con questo si chiude la lista iniziale (upload→webshell e auto-submit erano gli ultimi pezzi).
