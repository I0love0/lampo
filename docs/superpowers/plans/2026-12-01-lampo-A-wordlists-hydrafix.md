# lampo A — wordlist configurabili + fix fail-string hydra — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Rendere le wordlist di lampo configurabili (cartelle + ruoli nominati, override da config/CLI) e correggere la fail-string di hydra (niente piu' falsi positivi) usando un marcatore della pagina di login verificato dal probe.

**Architecture:** Si estende `WordlistIndex` (ruoli ampliati + `from_config` che unisce dir di default, toml e `--wordlist-dir`, con override per-ruolo). CLI e RunManager costruiscono l'indice con `from_config`. In `WebExploitUnit._hydra_web` la fail-string si deriva da un marcatore del form di login (campo password / action / title) presente nella risposta del probe, con fallback.

**Tech Stack:** Python 3.13, `tomllib` (stdlib), nessuna dipendenza nuova. Test via fixture dir + FakeRunner.

**Spec:** `docs/superpowers/specs/2026-12-01-lampo-A-wordlists-hydrafix-design.md`

## Global Constraints

- **Python 3.13**; niente dipendenze nuove; **dir inesistenti ignorate** (no crash).
- **hydra non deve segnalare credenziali valide false**: la fail-string e' un marcatore del login verificato nel probe, non una parola generica.
- Provenienza invariata (i comandi portano il path della wordlist).

## Review Focus

- **`--wordlist-dir` / dir di config inesistente** → ignorata, nessun crash → Task 1/2.
- **Override `[roles]` nel toml** → rispettato (vince sul candidato automatico) → Task 1.
- **hydra `F=`** = marcatore del login presente nel probe (non `invalid`) → Task 3.
- **Marcatore non trovato nel probe** → fallback (euristica a parole, poi `invalid`), nessun crash → Task 3.
- **Nessuna regressione**: i test esistenti (incl. hydra web) restano verdi → tutti.

---

### Task 1: WordlistIndex configurabile (ruoli + from_config)

**Files:**
- Modify: `lampo/wordlists.py`
- Test: `tests/test_wordlists.py`

**Interfaces:**
- Produces: `DEFAULT_DIRS`; `ROLES` ampliato (`web_dirs, dns, passwords, usernames, ssh_creds, ftp_creds, lfi, xss, web_shells`, con candidati reali SecLists e tier small/medium/large); `WordlistIndex.from_config(extra_dirs=None, config_path=None) -> WordlistIndex` (unisce DEFAULT_DIRS + `dirs` del toml + extra_dirs, filtra inesistenti; applica `[roles]`); `get(role, tier)` rispetta gli override; `roles() -> dict[str, Path]` (ruoli risolti, per la GUI futura).

- [ ] **Step 1: Write the failing test**

```python
def test_from_config_merges_dirs_and_role_override(tmp_path):
    (tmp_path/"sl/Discovery/Web-Content").mkdir(parents=True)
    (tmp_path/"sl/Discovery/Web-Content/common.txt").write_text("a\n")
    custom = tmp_path/"c"; custom.mkdir(); (custom/"p.txt").write_text("x\n")
    cfg = tmp_path/"wl.toml"
    cfg.write_text(f'dirs = ["{tmp_path/"sl"}"]\n[roles]\npasswords = "{custom/"p.txt"}"\n')
    idx = WordlistIndex.from_config(extra_dirs=[Path("/no/such")], config_path=cfg)
    assert idx.get("web_dirs", "small").name == "common.txt"
    assert str(idx.get("passwords", "small")) == str(custom/"p.txt")  # override vince
```

- [ ] **Step 2: Run it, verify it fails** → FAIL.
- [ ] **Step 3: Implement** `DEFAULT_DIRS`, `ROLES` ampliato, `from_config` (merge+filtra+override), `get` con override, `roles()`.
- [ ] **Step 4: Run tests** → PASS; `pytest -q` verde.
- [ ] **Step 5: Commit** — `"feat(A): configurable wordlist roles + from_config"`.

---

### Task 2: Wiring CLI + RunManager + ruoli creds servizi

**Files:**
- Modify: `lampo/cli.py` (`--wordlist-dir`), `lampo/web/runner.py` (RunManager usa from_config), `lampo/units/web_exploit.py` (`_hydra_services` usa `ssh_creds`/`ftp_creds`)
- Test: `tests/test_cli_submit.py` (o test_webui) + `tests/test_web_exploit.py`

**Interfaces:**
- Consumes: `WordlistIndex.from_config` (T1).
- Produces: flag CLI `--wordlist-dir DIR` (ripetibile) → `WordlistIndex.from_config(extra_dirs=...)` in `cli.main`; `RunManager.start` costruisce l'indice con `from_config`; `_hydra_services` sceglie la passlist per protocollo (`ssh_creds`/`ftp_creds` se presenti, altrimenti `passwords`).

- [ ] **Step 1: Write the failing test** — `main([...,"--wordlist-dir", str(d)])` non crasha e la run trova il flag su un blob; `_hydra_services` per ssh usa la passlist ssh se il ruolo esiste (verifica il path nel comando con un indice fixture).
- [ ] **Step 2: Run it, verify it fails** → FAIL.
- [ ] **Step 3: Implement** il flag CLI, l'uso di `from_config` in RunManager, la scelta passlist in `_hydra_services`.
- [ ] **Step 4: Run tests** → PASS; `pytest -q` verde.
- [ ] **Step 5: Commit** — `"feat(A): --wordlist-dir + from_config wiring + service cred roles"`.

---

### Task 3: Fix fail-string hydra (marcatore del login)

**Files:**
- Modify: `lampo/units/web_exploit.py`
- Test: `tests/test_web_exploit.py`

**Interfaces:**
- Produces: `WebExploitUnit._fail_marker(form, probe_html) -> str`: candidati `['name="<pass_field>"', form["action"], <title>]`; sceglie il **primo presente in `probe_html`**; se nessuno → vecchia euristica a parole (`_FAIL_HINTS`), poi `"invalid"`. `_hydra_web` usa `F=<marcatore>`.

- [ ] **Step 1: Write the failing test**

```python
def test_hydra_fail_marker_from_login_form(tmp_path):
    login = '<form action="/index.php" method="post"><input name="user"><input type="password" name="password"></form>'
    runner = FakeRunner(
        outputs={"curl": login, "hydra": "[80][http-post-form] host: h login: a password: b"},
        match={"-d ": login},  # il probe (POST errato) rivede la pagina di login
    )
    asyncio.run(WebExploitUnit().run(_ctx_url(tmp_path, runner, level=Level.SOLVE)))
    hydra = [c for c in runner.calls if c[0]=="hydra" and "post-form" in " ".join(c)][0]
    body = " ".join(hydra)
    assert 'F=name="password"' in body
    assert "F=invalid" not in body
```

- [ ] **Step 2: Run it, verify it fails** → FAIL.
- [ ] **Step 3: Implement** `_fail_marker` e usalo in `_hydra_web`.
- [ ] **Step 4: Run full suite** → verde (i test hydra esistenti restano verdi).
- [ ] **Step 5: Commit** — `"fix(A): hydra fail-string from login marker (no more false positives)"`.

---

## Note di esecuzione

- Smoke manuale facoltativo: ri-lanciare lampo su una login CTF e verificare che hydra non segnali piu' ogni combinazione.
- Fasi successive: B (opzioni per-azione in GUI), C (Burp), D (handoff tool).
