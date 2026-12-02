# Fase E — Attacco ai cookie di sessione — Piano di implementazione

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Dare a lampo una unit deterministica che si procura una sessione, riconosce un token di sessione non firmato e lo attacca (tampering ID + SQLi nel cookie), validando i flag con `harvest_flags`.

**Architecture:** Un modulo puro `lampo/token.py` (decode/encode/ispezione del token) e una unit isolata `lampo/units/cookie_attack.py` (`CookieAttackUnit`, category `web`, cost 4). Le richieste HTTP passano da `ctx.runner.run(["curl", ...])` (quindi proxy di Fase C + kill-su-timeout di `runner.py`). Nessuna modifica alle unit esistenti.

**Tech Stack:** Python 3 (stdlib: `base64`, `json`, `urllib.parse`, `re`, `dataclasses`), `curl` come tool esterno, pytest + `FakeRunner`.

**Spec:** `docs/superpowers/specs/2026-12-02-lampo-E-cookie-attack-design.md`

## Global Constraints

- Deterministico, niente IA nel percorso di risoluzione.
- Non distruttivo: UNA sola registrazione usa-e-getta, attacchi di sola lettura (GET), payload fissi.
- Agisce solo sul bersaglio dato; mai auto-submit; un flag è validato solo se `source==TARGET` (via `harvest_flags`).
- Multi-cookie consapevole: conserva e re-invia l'intero jar; attacca solo il cookie che `decode_token` parsa; un token **firmato** (JWT con firma) si segnala ma NON si attacca.
- TDD (RED→GREEN); `python3 -m pytest -q` intero verde a fine fase.
- Commit: `Co-Authored-By: Claude Opus 4.8 <noreply@anthropic.com>`.

## Review Focus

- Sessione multi-cookie (`PHPSESSID` + `login`): il jar completo va re-inviato a OGNI richiesta d'attacco, altrimenti l'area autenticata risponde da sloggato e la unit non trova nulla pur "funzionando". (Task 2)
- JWT firmato: `decode_token` lo marca `signed=True` e la unit NON lo attacca. (Task 1 + Task 2)
- Nessun form di registrazione e nessun `--cookie` e nessuna cred: la unit ritorna `[]` pulita, nessun crash. (Task 2)
- Cookie che decodifica a JSON ma senza campo intero: nessun tentativo di tampering/SQLi (solo eventuale nota). (Task 3/4)
- `curl` assente (`ToolResult.missing`): nessun crash, la run prosegue. (Task 2)

## File Structure

- `lampo/token.py` (nuovo): codec puro del token.
- `lampo/units/cookie_attack.py` (nuovo): la unit.
- `lampo/units/__init__.py` (modifica): aggiungere `"cookie_attack"` a `_UNIT_MODULES`.
- `tests/test_token.py`, `tests/test_cookie_attack.py` (nuovi).

---

### Task 1: `lampo/token.py` — codec puro del token

**Files:**
- Create: `lampo/token.py`
- Test: `tests/test_token.py`

**Interfaces:**
- Produces:
  - `@dataclass Token: obj: Any; chain: list[str]; signed: bool`
    (`chain` = trasformazioni applicate in decodifica, es. `["url","b64"]`; encode le inverte)
  - `decode_token(value: str) -> Token | None`
  - `encode_token(tok: Token) -> str`
  - `int_fields(obj: Any) -> list[str]` (chiavi top-level con valore `int`)
  - `set_field(tok: Token, key: str, value) -> Token`

- [ ] **Step 1: Test RED** in `tests/test_token.py`:
  - `decode_token("eyJJRCI6NzN9").obj == {"ID": 73}` e `signed is False`;
  - round-trip: `encode_token(set_field(decode_token("eyJJRCI6NzN9"), "ID", 1))` decodifica a `{"ID":1}`;
  - `int_fields({"ID":73,"u":"a"}) == ["ID"]`;
  - un JWT `"aaa.bbb.ccc"` (header/payload b64) → `decode_token(...).signed is True`;
  - `decode_token("nonsense!!") is None`.
- [ ] **Step 2: Eseguire i test, verificare FAIL** (`ModuleNotFoundError`/`AttributeError`).
- [ ] **Step 3: Implementare** `Token`, `decode_token` (url-decode opzionale → base64 std/urlsafe con padding tollerato → `json.loads`; se il valore ha 3 segmenti `.` base64 → JWT, `signed=True`, `obj`=payload), `encode_token` (inverte `chain`), `int_fields`, `set_field`.
- [ ] **Step 4: Eseguire i test, verificare PASS.**
- [ ] **Step 5: Commit.**

---

### Task 2: `CookieAttackUnit` — scheletro, acquisizione sessione, nota token non firmato

**Files:**
- Create: `lampo/units/cookie_attack.py`
- Modify: `lampo/units/__init__.py` (`_UNIT_MODULES` += `"cookie_attack"`)
- Test: `tests/test_cookie_attack.py`

**Interfaces:**
- Consumes: `BaseUnit`, `Ctx`, `Finding`, `harvest_flags`, `proxy_args`, `decode_token`/`int_fields`, `_parse_login_form` (da `web_exploit`).
- Produces:
  - `class CookieAttackUnit(BaseUnit)` con `category="web"`, `cost=4`, `matches(ctx)->int|None` (None a SAFE; priorità alta su target URL / `config.url`), `async run(ctx)->list[Finding]`
  - helper: `_parse_set_cookie(headers: str) -> dict[str,str]`, `_cookie_header(jar: dict) -> str`, `_find_register(html: str) -> str | None`, `async _acquire_session(ctx) -> tuple[dict, str] | None` (jar + endpoint autenticato), `_target_cookie(jar) -> tuple[str, Token] | None`

- [ ] **Step 1: Test RED** (`FakeRunner` con `match`):
  - `matches` → `None` a `Level.SAFE`, non-`None` a `Level.SOLVE` su URL;
  - con `match` che simula landing (login+register), register `200`, login `302` con `Set-Cookie: login=eyJJRCI6NzN9` e `Location: home.php`: `run` registra UNA volta (verifica su `runner.calls`), cattura il jar, e emette una nota `web` "token di sessione non firmato";
  - nessun register e nessun `config.cookie` → `run` ritorna `[]`;
  - `config.cookie="login=eyJJRCI6NzN9"` → usa quello, niente registrazione.
- [ ] **Step 2: Eseguire i test, verificare FAIL.**
- [ ] **Step 3: Implementare** `matches`, `_parse_set_cookie`/`_cookie_header`/`_find_register`, `_acquire_session` (curl `-i` senza `-L`; ramo `config.cookie` → jar da stringa, endpoint `_base_url(ctx)`+`config.path`; ramo auto: landing→login form→register→login→jar+`Location`), `_target_cookie` (primo cookie che `decode_token` parsa; preferisci quello con `int_fields`), e la nota token-non-firmato (source non-TARGET). Registrare la unit; aggiungere a `_UNIT_MODULES`.
- [ ] **Step 4: Eseguire i test, verificare PASS.**
- [ ] **Step 5: Commit.**

---

### Task 3: Attacco 1 — tampering dell'ID (impersonazione/BOLA)

**Files:**
- Modify: `lampo/units/cookie_attack.py`
- Test: `tests/test_cookie_attack.py`

**Interfaces:**
- Produces: `async _tamper(ctx, jar: dict, name: str, tok: Token, endpoint: str) -> list[Finding]`

- [ ] **Step 1: Test RED**: `FakeRunner` dove l'endpoint autenticato con `{"ID":1}` riflette una pagina contenente `flag{...}` mentre il mio ID no; assert che `run` (o `_tamper`) emetta il finding flag via `harvest_flags`. Un endpoint che riflette lo stesso contenuto per tutti gli ID → nessun flag, nessun falso positivo.
- [ ] **Step 2: Eseguire, verificare FAIL.**
- [ ] **Step 3: Implementare** `_tamper`: baseline (mio ID) + risposta sloggato; per ogni campo di `int_fields`, valori candidati fissi (es. `1..8` e `id±1`), `set_field`→`encode_token`→richiesta col jar completo (solo il cookie bersaglio cambia); `harvest_flags` su risposte autenticate diverse dal baseline. Agganciare `_tamper` in `run`.
- [ ] **Step 4: Eseguire, verificare PASS.**
- [ ] **Step 5: Commit.**

---

### Task 4: Attacco 2 — SQLi nel cookie (boolean + UNION + estrazione)

**Files:**
- Modify: `lampo/units/cookie_attack.py`
- Test: `tests/test_cookie_attack.py`

**Interfaces:**
- Produces: `async _sqli(ctx, jar, name, tok, endpoint) -> list[Finding]`

- [ ] **Step 1: Test RED**: `FakeRunner` con `match` dove iniettando nel valore del cookie bersaglio una UNION che seleziona il flag (es. substring `UNION SELECT` + `here_is_the_flag`) l'endpoint riflette `flag{...}`; assert flag raccolto. Caso boolean: `AND 1=1` riflette un contenuto, `AND 1=2` vuoto → iniezione confermata.
- [ ] **Step 2: Eseguire, verificare FAIL.**
- [ ] **Step 3: Implementare** `_sqli`: per ogni campo iniettabile, conferma boolean (`<v> AND 1=1` vs `AND 1=2`, contesto numerico); se riflessa, marker UNION per numero colonne (1..k) e posizione; enumerazione `information_schema` (tabelle/colonne), poi dump; `harvest_flags` su ogni valore riflesso. Payload fissi (documentati nel test). Agganciare `_sqli` in `run`.
- [ ] **Step 4: Eseguire, verificare PASS.**
- [ ] **Step 5: Commit.**

---

### Task 5: Integrazione end-to-end + suite intera verde

**Files:**
- Test: `tests/test_cookie_attack.py`

- [ ] **Step 1: Test RED** end-to-end: un unico `FakeRunner` che simula l'intera catena "snack challenge" (landing con login+register → register 200 → login 302 `Set-Cookie: login={"ID":73}` / `Location: home.php` → `home.php` riflette lo username → iniezione UNION nel cookie riflette `flag{...}`); assert che `CookieAttackUnit().run(ctx)` restituisca un Finding categoria `flag` col valore atteso, con UNA sola registrazione.
- [ ] **Step 2: Eseguire, verificare FAIL/then PASS dopo il wiring.**
- [ ] **Step 3: `python3 -m pytest -q` INTERO verde.**
- [ ] **Step 4: Commit.**

## Self-review

Coperti tutti i goal dello spec (codec, acquisizione+auto-registrazione, nota non-firmato, tampering, SQLi, validazione `harvest_flags`, registrazione unit). Nomi/firme coerenti tra i task (`Token`, `decode_token`/`encode_token`/`int_fields`/`set_field`, `_acquire_session`/`_target_cookie`/`_tamper`/`_sqli`). Review Focus con test assegnati (multi-cookie→Task2, JWT firmato→Task1/2, no-op→Task2, no-int-field→Task3/4, curl assente→Task2). Proporzione: piano più corto dello spec, firme invece di corpi.
