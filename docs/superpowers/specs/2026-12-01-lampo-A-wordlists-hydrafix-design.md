# Design — lampo A: WordlistManager configurabile + fix fail-string hydra

Data: 2026-12-01 · Stato: bozza (in attesa di approvazione) · Autore: poldo (+ Claude)
Base: lampo su `main`. Riferimenti: WordlistManager di smile/phantom; run reale su
`sn4ck-sh3nan1gans` (flood di falsi positivi hydra).

---

## 1. Intento e perché

Due correzioni che sbloccano le challenge web e tolgono il rumore:

1. **WordlistManager configurabile** — oggi lampo auto-scopre solo pochi ruoli da
   percorsi fissi. Deve: **collegare cartelle** (anche quelle che indichi tu), con
   **ruoli nominati** (come smile), scelti per-azione, con provenienza (quale file).
2. **Fix del falso-positivo di hydra** — sul login reale hydra ha marcato *ogni*
   combinazione come valida: la fail-string era `invalid`, parola **assente** nella
   pagina d'errore, quindi hydra non trovava mai il "fallimento". Da risolvere con
   un criterio robusto.

Principi invariati: deterministico, nessuna IA, provenienza, flag validato solo da TARGET.

## 2. Obiettivi

### 2.1 WordlistManager
- **Sorgenti configurabili**: dir di default (`/usr/share/seclists`,
  `/usr/share/wordlists`) **+** dir aggiunte da `--wordlist-dir DIR` (ripetibile) e
  da un file `~/.config/lampo/wordlists.toml` (`dirs = [...]`, e `[roles]` per
  override espliciti `ruolo = "/percorso"`).
- **Ruoli nominati** (più di oggi), con candidati + scaglione small/medium/large:
  `web_dirs, dns, passwords, usernames, ssh_creds, ftp_creds, lfi, xss, web_shells`.
- `WordlistIndex.get(role, tier)` / `best(role)` / `roles()` (per la GUI, in B).
- **Provenienza**: i comandi già portano il path della wordlist usata.

### 2.2 Fix fail-string hydra
- La fail-string `F=` non è più una parola generica. Si deriva un **marcatore della
  pagina di login** che è presente quando il login FALLISCE (si resta sul form) e
  assente quando RIESCE (redirect/area autenticata):
  1. candidato primario: `name="<pass_field>"` (il campo password del form, già
     parsato) — molto stabile;
  2. fallback: l'`action` del form, o il `<title>` della pagina;
  3. si **verifica** che il marcatore sia presente nella risposta di un login
     errato (probe già esistente); se sì → `F=<marcatore>`; altrimenti si tenta la
     vecchia euristica a parole, infine `invalid`.
- Effetto: a login riuscito il marcatore sparisce → hydra riconosce il successo;
  niente più flood di falsi positivi.

## 3. Non-obiettivi
- Niente opzioni per-azione nella GUI (è la fase **B**), niente Burp (fase **C**),
  niente handoff ai tool (fase **D**).
- Non si crea una collezione di wordlist nuova: si **indicizza** ciò che c'è e si
  rende configurabile.

## 4. Anti-obiettivi
- hydra che segnala credenziali valide che non lo sono (il bug di oggi).
- Rompere la run su una `--wordlist-dir` inesistente (va ignorata, non crash).

## 5. Vincoli
- Python 3.13; `tomllib` (stdlib) per il config; nessuna dipendenza nuova.
- Test deterministici: wordlist su dir fixture; hydra via FakeRunner con risposte
  registrate (pagina di login + probe), nessun traffico reale.

## 6. Approcci considerati
- **A — estendere `WordlistIndex` + derivare F= dal form** *(scelto)*: minimo
  impatto, riusa parser form e probe già presenti.
- **B — portare di peso il WordlistManager di phantom**: scartato, troppo codice e
  dipendenze; a lampo bastano ruoli + dir configurabili.

## 7. Design deciso

### 7.1 `lampo/wordlists.py` (esteso)
- `DEFAULT_DIRS = [/usr/share/seclists, /usr/share/wordlists]`.
- `ROLES`: dict ruolo → {tier → [candidati relativi]}, ampliato (vedi 2.1), con
  percorsi SecLists reali.
- `WordlistIndex.from_config(extra_dirs=None, config_path=None)`: unisce
  default + `[dirs]` del toml + `extra_dirs` (CLI), filtrando quelle inesistenti;
  applica gli override `[roles]`.
- `get(role, tier)`, `best(role)`, `roles()` (lista ruoli con il file risolto, per B).

### 7.2 CLI / config
- Flag `--wordlist-dir DIR` (ripetibile) in `cli.py`; passato a `WordlistIndex`.
- Config opzionale `~/.config/lampo/wordlists.toml`:
  ```toml
  dirs = ["/home/poldo/wordlists", "/opt/mylists"]
  [roles]
  passwords = "/home/poldo/wordlists/ctf/rockyou.txt"
  ```
- La web `RunManager` costruisce `WordlistIndex.from_config()` (stesse regole).

### 7.3 Unit
- `WebProbeUnit` (content discovery) → `web_dirs`; `WebExploitUnit._hydra_web` →
  `usernames`+`passwords`; `_hydra_services` → `usernames`+`ssh_creds`/`ftp_creds`.
  Tier dal livello (small a solve, large ad aggressive).

### 7.4 Fix hydra (`WebExploitUnit._hydra_web`)
- Nuova `_fail_marker(form, page_html, probe_html)`:
  - costruisce i candidati `[f'name="{pass_field}"', action, <title>]`;
  - sceglie il **primo candidato presente nella risposta del probe** (login errato);
  - se nessuno, prova la vecchia euristica a parole, poi `invalid`.
- `F=<marcatore>` nel comando hydra.

## 8. Decisioni che ho preso io (da verificare)
- Config in `~/.config/lampo/wordlists.toml` + `--wordlist-dir` (ripetibile).
- Marcatore primario = campo password del form (`name="..."`).
- Dir inesistenti silenziosamente ignorate.

## 9. Cosa resta al builder
- Lista esatta dei candidati per ruolo (percorsi SecLists) e i tier.
- Fixture di test (SecLists finto, pagine login/probe).

## 9.1 Domande aperte per l'utente
Nessuna bloccante. Se vuoi un percorso/forma diversa per il config dimmelo; procedo
al piano appena approvi.
