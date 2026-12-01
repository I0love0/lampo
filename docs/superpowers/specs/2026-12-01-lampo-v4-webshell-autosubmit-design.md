# Design — lampo Fase 4: upload→webshell→RCE + auto-submit CTFd/rCTF

Data: 2026-12-01 · Stato: bozza (in attesa di approvazione) · Autore: poldo (+ Claude)
Base: lampo su `main` (v1 + v2 + v3).

---

## 1. Intento e perché

Chiudere la lista iniziale con gli ultimi due pezzi:

- **upload→webshell→RCE**: dove c'e' un upload non filtrato, carica una webshell,
  la esegue e legge `/flag.txt` (e path comuni). E' l'automazione della tecnica
  usata a mano sulla CTF "Shells' Revenge".
- **auto-submit**: una volta trovato un flag **validato**, inviarlo alla
  piattaforma **CTFd** o **rCTF**.

Principi (invariati e rafforzati):
- **webshell = sfruttamento**: parte **solo da `solve` in su** (come il resto della
  `WebExploitUnit`), **solo sul bersaglio dato**, **non distruttivo** (si legge il
  flag, non si cancella/danneggia). Contesto CTF/autorizzato assunto.
- **auto-submit = azione verso l'esterno**: parte **solo se l'utente fornisce la
  config** della piattaforma (URL + challenge-id + token). lampo **non gestisce,
  non memorizza e non inventa** il token: lo passi tu da riga di comando; senza
  config non si invia nulla.

## 2. Obiettivi

1. **`WebExploitUnit._upload_webshell`** (gated come la unit, `solve`+):
   - individua un form con `<input type="file">`;
   - carica una webshell (PHP, con qualche estensione per i filtri deboli:
     `.php`/`.phtml`/`.php5`) via `curl` multipart;
   - ricava il path caricato dalla risposta (URL/href) o prova dir comuni
     (`/uploads/…`);
   - esegue via `?cmd=`: `id`, `cat /flag.txt`, `cat flag.txt`,
     `find / -name 'flag*'…`; **`harvest_flags`** sull'output.
   - Tool/condizioni mancanti → degrada senza crash.
2. **`submit.py`** + flag CLI: dopo una run con flag validato, se la config submit
   e' presente, invia a **CTFd** (`POST /api/v1/challenges/attempt`) o **rCTF**
   (`POST /api/v1/challs/<id>/submit`), e riporta l'esito (corretto/errato/gia'
   risolto) come riga di report. Nessun invio senza config.
3. Invariati: motore, provenienza, guard, GUI (la webshell e' dentro la web unit;
   l'auto-submit resta per ora **solo da CLI**).

## 3. Non-obiettivi

- Nessun invio automatico **senza** config esplicita dell'utente.
- Niente gestione/persistenza di token o login alla piattaforma: li passa l'utente.
- Niente azioni distruttive sul bersaglio; niente bersagli diversi da quello dato.
- Auto-submit dalla **GUI** fuori scope (per ora CLI).

## 4. Anti-obiettivi

- Caricare/eseguire shell a livello `safe`.
- Inviare un flag che non sia **validato** (source TARGET), o inviarlo senza che
  l'utente abbia configurato la piattaforma.
- Lasciare il token in chiaro nel report/log.

## 5. Vincoli

- Python 3.13; `curl` (presente) per upload ed esecuzione; per il submit uso
  `httpx`/`urllib` (stdlib) — niente tool esterni.
- Test deterministici via **FakeRunner** (webshell) e un **trasporto HTTP finto**
  (submit): nessun traffico reale verso bersagli o piattaforme nei test.

## 6. Approcci considerati

- **A — webshell dentro `WebExploitUnit`, submit come modulo post-run** *(scelto)*:
  la webshell e' sfruttamento web (stessa unit/gating); l'auto-submit agisce sul
  **risultato finale** (un flag), quindi non e' una unit ma un passo dopo
  `Engine.run`, nella CLI.
- **B — tutto in una nuova unit**: scartato; l'auto-submit non e' per-bersaglio ma
  per-risultato, non si modella bene come unit.

## 7. Design deciso

### 7.1 Upload→webshell (`units/web_exploit.py`)

- `_parse_upload_form(html) -> dict|None` (HTMLParser): primo form con
  `<input type="file">` → `{action, file_field}`.
- `_upload_webshell(ctx)`: per ogni nome/estensione candidato, `curl -F
  "<file_field>=@<shell>;type=application/x-php" <action>`; dalla risposta estrae
  l'URL della shell (regex `href`/path `/uploads/...`). Poi `curl "<shellurl>?cmd=<c>"`
  per i comandi flag; `harvest_flags` sull'output. Si ferma al primo flag.
- Gating: gia' garantito da `WebExploitUnit.matches` (None a `safe`).

### 7.2 Auto-submit (`submit.py` + CLI)

- Nuovi campi `RunConfig`: `platform` (`ctfd`|`rctf`|None), `submit_url`,
  `challenge_id`, `submit_token`. Flag CLI: `--platform`, `--submit-url`,
  `--challenge-id`, `--submit-token`.
- `submit_flag(config, flag, http=<transport>) -> SubmitResult(status, detail)`:
  - CTFd: `POST {submit_url}/api/v1/challenges/attempt`, header `Authorization:
    Token {token}`, body `{challenge_id, submission: flag}`; interpreta
    `data.status` (correct/incorrect/already_solved).
  - rCTF: `POST {submit_url}/api/v1/challs/{challenge_id}/submit`, header
    `Authorization: Bearer {token}`, body `{flag}`; interpreta la risposta.
  - `http` e' iniettabile (nei test un trasporto finto); di default un wrapper
    stdlib/httpx. **Il token non finisce mai nel report/log.**
- Wiring in `cli.main`: dopo `Engine.run`, se `result.flag` e `config.platform`,
  chiama `submit_flag` e stampa/riporta l'esito (senza il token).

### 7.3 Sicurezza

- webshell: solo `solve`+, solo `ctx.target`, non distruttivo.
- submit: solo con config esplicita; solo flag **validato**; token mai loggato.

## 8. Decisioni che ho preso io (da verificare)

- **webshell dentro `WebExploitUnit`** (stesso gating), **submit come modulo CLI**
  post-run.
- Piattaforme: **CTFd e rCTF** (le piu' comuni). Token via `--submit-token`
  (non lo gestisco io).
- Webshell **PHP** (estensioni `.php/.phtml/.php5`); comandi di lettura flag
  deterministici; non distruttivi.
- Auto-submit **solo CLI** per ora (GUI in seguito).

## 9. Cosa resta al builder

- Formato esatto di richiesta/risposta CTFd/rCTF e parsing dell'esito.
- Lista comandi/estensioni webshell e regex per il path caricato.
- Fixture di test (risposta upload, output shell, risposte piattaforma).

## 9.1 Domande aperte per l'utente

Nessuna bloccante (scope e principi gia' concordati). Procedo al piano appena
approvi. Se vuoi altre piattaforme oltre CTFd/rCTF, dimmelo.
