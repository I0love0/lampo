# Design — lampo v2: GUI web locale + nuove categorie

Data: 2026-12-01 · Stato: **APPROVATO** (utente, 2026-12-01) · Autore: poldo (+ Claude)
Base: lampo v1 (su `main`, `/home/poldo/test/lampo`).

> **Deciso: i tool esterni mancanti li installa Claude durante lo sviluppo**
> (apt/gem, eventuale sudo); a runtime le unit degradano comunque a "non disponibile".
> Consegna: Fase 1 = streaming + UI; Fase 2 = le 4 categorie.

---

## 1. Intento e perché

Due aggiunte alla v1, decise con l'utente:

1. **Una GUI web locale** per usare lampo senza riga di comando: inserisci un
   bersaglio (o carichi un file), scegli livello/formato-flag/contesto, premi
   **Avvia**, guardi l'avanzamento **dal vivo** (ogni finding mentre atterra, con
   tool e comando), vedi il **flag** evidenziato e sfogli il report completo con
   provenienza.
2. **Coprire "quasi tutti" i tipi di challenge**: oltre a web/crypto/servizi, si
   aggiungono **steganografia, forensics, encoding/misc e binary/reversing
   (assistito)**. **OSINT escluso** per scelta dell'utente.

Restano i principi della v1: **deterministico, nessuna IA visibile, provenienza
totale**, flag validato solo se viene dal bersaglio.

**Perché è fattibile a basso costo.** Il motore v1 è già agnostico rispetto alla
categoria (unit + registry + scheduler + report). La GUI è uno **strato sottile**
sopra `Engine.run`; ogni nuovo tipo è una **nuova unit**. Il cuore non si tocca.

**Nota onesta (senza IA).** binary/pwn e reversing non si "auto-risolvono" in modo
deterministico come crypto o stego: la relativa unit fa **triage assistito**
(estrazione, checksec, strings, automazioni note) e mette in evidenza ciò che
serve all'utente, senza pretendere di arrivare al flag da sola.

## 2. Obiettivi

1. **GUI web** servita in locale (solo `127.0.0.1`), che avvolge il motore:
   - input: bersaglio testuale **o upload di un file**; opzioni livello/`--flag-format`/
     cookie/header/creds/path/max-time;
   - avanzamento **live** (findings in streaming, quale tool/comando sta girando);
   - flag evidenziato; report completo (md/json) consultabile e scaricabile;
   - **agnostica**: le unit nuove compaiono senza modifiche alla UI.
2. **Streaming reale** dal motore: un callback `on_event` emette i findings mentre
   vengono raccolti (serve alla UI e **risolve il minore "streaming" della v1**).
   Lo stesso callback, da CLI, accende l'output **live** nel terminale (altro
   minore v1 chiuso).
3. **Nuove unit** (plugin, provenienza + guard anti-falso-positivo come in v1):
   - **steganografia**, **forensics**, **encoding/misc**, **binary/reversing (assistito)**.
4. **La CLI continua a funzionare**: UI e CLI condividono lo stesso motore.
5. Nessuna IA visibile; il seam muto resta spento.

## 3. Non-obiettivi

- Nessuna autenticazione/multi-utente; **nessuna esposizione su rete** (solo loopback).
- Niente **OSINT**.
- Nessun **auto-solve** per pwn/reversing: solo triage assistito.
- La GUI **non sostituisce** la CLI; la affianca.
- Niente infrastruttura pesante (Docker/DB/isolamento browser): fuori scopo.

## 4. Anti-obiettivi (fallimento anche se "funziona")

- UI che si **blocca** su scansioni lunghe: deve essere in streaming e la run
  deve essere **annullabile** dalla pagina.
- Qualsiasi **chiacchiera/IA** nell'esperienza.
- Server raggiungibile da **fuori** il loopback.
- Inventare risultati o perdere la provenienza.

## 5. Vincoli

- Parrot 7.4, **Python 3.13**; si **riusa** il motore v1 (nessuna riscrittura).
- **FastAPI + uvicorn** (un solo worker: il buffer SSE vive nel processo, come
  ctfhive). Frontend **vanilla** (HTML/CSS/JS, nessun framework pesante).
- **Upload file** per stego/forensics/binary (la CLI già accetta percorsi file).
- Tool esterni per le nuove unit (verificare presenza, degradare a "non
  disponibile" per-tool): `exiftool, binwalk, steghide, zsteg, foremost, strings,
  tshark, file, nm, checksec, radare2/r2`, e `zbarimg` (QR). Alcuni potrebbero
  mancare su Parrot → la unit lo registra e prosegue.
- Dipendenze nuove: `fastapi`, `uvicorn` (UI); eventuale `pwntools` (già presente)
  per binary. `volatility` solo se presente.

## 6. Approcci considerati

- **A — UI web sottile sopra il motore + unit nuove.** *(scelto, unica via sensata)*
  FastAPI avvolge `Engine.run`; SSE per lo streaming; frontend a pagina singola;
  ogni categoria è una unit. Consegna **UI prima** (subito usabile su
  web/crypto/servizi), categorie a seguire; la UI le mostra automaticamente.
- **B — infrastruttura ricca stile ctfhive** (tabellone, Docker, isolamento,
  DB condiviso): scartata, peso inutile per un tool locale, rallenta.
- **C — app desktop / TUI**: scartata, l'utente ha scelto la **web UI**.

## 7. Design deciso

### 7.1 Streaming dal motore (abilitante)

`Engine(registry, config, on_event=None)`. Nel worker, dopo aver aggiunto un
finding allo store, si chiama `on_event(Event(kind, payload))` con `kind` in
`{"unit_start","tool_start","finding","flag","unit_done","done"}`. Default `None` =
nessun effetto (retro-compatibile: i test v1 restano verdi). La UI passa un callback
che mette gli eventi in una `asyncio.Queue` (→ SSE); la CLI passa un callback che
chiama `Reporter.render_live`.

**Granularità "quale comando sta girando" (deciso dopo revisione).** Per avere il
live *per-comando* senza cambiare il contratto delle unit (ritornano una lista),
l'evento `tool_start` nasce dentro `ToolRunner.run`: il `Ctx` porta un `emit`
opzionale che il runner chiama a ogni comando (`tool_start` con tool+comando). Così
una unit lunga (feroxbuster, services, binary) non resta muta: si vede ogni comando
partire. I findings restano a granularità unit (emessi dal motore). Nessuna unit
esistente cambia firma.

### 7.2 GUI web (`lampo/web/`)

- `app.py` (FastAPI). Endpoint:
  - `GET /` → pagina singola (static).
  - `POST /api/run` → avvia una run (bersaglio + opzioni); ritorna `run_id`.
  - `POST /api/upload` → carica un file challenge; ritorna un path usabile come
    bersaglio.
  - `GET /api/events/{run_id}` → **SSE**: `unit_start/finding/flag/done`.
  - `GET /api/report/{run_id}` → `report.md`/`report.json`.
  - `POST /api/cancel/{run_id}` → **annulla** la run (cancellazione cooperativa).
- La run gira in un task di sfondo che esegue `Engine.run` col callback→queue.
- **Un solo worker uvicorn** (buffer SSE in-process). Bind **127.0.0.1**.
- Frontend: un form (bersaglio/upload + opzioni), un log live, un pannello flag,
  una tabella provenienza (valore | categoria | tool | comando | sorgente), link
  al report. Nessuna dipendenza JS esterna.
- Avvio: `python3 -m lampo.web` (o `lampo-web`), apre su `http://127.0.0.1:<porta>`.

### 7.3 Rilevazione estesa (`detect.py`)

`detect_file_kind` riconosce anche: **immagini** (PNG/JPG/GIF/BMP), **audio** (WAV),
**pcap**, **ELF/PE**, oltre a PEM/HASH/B64/ARCHIVE già presenti. La categoria
giusta viene scelta dalle `matches()` delle unit sul `file_kind`.

### 7.4 Nuove unit (plugin)

- **StegoUnit** (`units/stego.py`, cost 2) — file immagine/audio: `exiftool`,
  `strings`, `binwalk`, `steghide extract` (passphrase vuota + eventuale
  `--creds`/wordlist piccola), `zsteg` (PNG/BMP, LSB). I blob estratti vengono
  **reimmessi** nella catena decoder/crypto. Flag con guard anti-falso-positivo.
- **ForensicsUnit** (`units/forensics.py`, cost 3) — file: `binwalk`/`foremost`
  (carving di file annidati), `tshark -r` per pcap, `volatility` se presente e se
  memory image. Estrae ed emette flag trovati.
- **EncodingUnit** (`units/encoding.py`, cost 1) — estende la catena decoder:
  base58/base85/ascii85, morse, QR/barcode via `zbarimg`, archivi. (Può essere
  un'estensione della unit crypto esistente o una unit a sé; da decidere dal builder.)
- **BinaryTriageUnit** (`units/binary.py`, cost 2, **assistita**) — file ELF/PE:
  `file`, `checksec`, `strings`, `nm`, `radare2` (`izz`, `afl`), `pwntools` per
  info; emette findings informativi + eventuali flag nelle stringhe. **Non**
  sfrutta: mette in evidenza, l'exploit lo guida l'utente.

### 7.4.1 Artefatti estratti (deciso dopo revisione)

La catena di decoder di `crypto_decoders.py` viene estratta in un **helper
condiviso** (nessun cambio di contratto: la unit crypto lo riusa) e riusato da
stego/encoding/forensics. Il re-processing degli artefatti estratti (blob da
steghide, file carvati da binwalk) è **inline nella unit** che li estrae: la unit
passa i byte estratti all'helper decoder e scansiona per flag. La **ricorsione
cross-unit profonda** (es. zip → png → stego → base64 ri-dispacciati dal motore
attraverso il registry) **non** entra in v2: resta un follow-up, così il cuore non
va riscritto. Copre bene lo stego/forensics a 1–2 livelli; il nesting profondo è un
limite noto.

### 7.5 Invariati

Provenienza, store, regola flag (validato solo da TARGET), `validated_flags_from_output`,
livelli, seam IA muto, report md/json: riusati senza modifiche di contratto.

### 7.6 Stack e struttura (aggiunte)

```
lampo/
  web/  app.py  static/ (index.html, app.js, style.css)
  units/ stego.py forensics.py encoding.py binary.py
  (motore v1 invariato, + on_event in scheduler.py)
```
Dipendenze nuove: `fastapi`, `uvicorn`. Test deterministici: unit su output
registrato (FakeRunner), stego/forensics su file fixture piccoli; la UI testata a
livello di endpoint (TestClient) con un motore finto/piccolo.

## 8. Decisioni che ho preso io (da verificare)

- **Web UI = FastAPI + SSE + frontend vanilla**, solo loopback, un worker.
- **Upload file** nella UI: sì (stego/forensics/binary lavorano su file).
- **binary/reversing = triage assistito** (nessun auto-exploit), come concordato.
- **encoding/misc**: lo realizzo estendendo la catena decoder (unit dedicata che
  riusa i decoder), per non gonfiare la unit crypto.
- Streaming via callback `on_event` (retro-compatibile, default spento).
- Consegna **UI prima**, poi le 4 categorie (la UI le mostra da sola).
- **Live per-comando**: evento `tool_start` dal `ToolRunner` via `Ctx.emit`; i
  findings restano per-unit. *(post-revisione)*
- **Artefatti estratti**: re-processing **inline** + helper decoder condiviso;
  ricorsione cross-unit profonda rinviata. *(post-revisione)*
- **Concorrenza UI**: **una sola run attiva** per volta (stato per `run_id`, con
  eventi SSE **bufferizzati** per riconnessione/replay); una nuova run mentre una è
  in corso viene rifiutata con un messaggio. *(post-revisione)*
- **Annullamento**: `task.cancel()` sul task di sfondo + **ToolRunner indurito**
  che uccide il sottoprocesso su `CancelledError` (try/finally) — chiude anche il
  minore "orfani" della v1. Nessun cambio di firma del motore. *(post-revisione)*
- **Porta/browser**: default **porta 8900**, apertura automatica del browser
  all'avvio (entrambe sovrascrivibili da flag). *(post-revisione)*

## 9. Cosa resta al builder

- Flag esatti dei tool per ogni nuova unit e loro tuning.
- Layout preciso del frontend; schema degli eventi SSE.
- Quali tool forensics cablare per primi; fixture di test.
- Firma esatta di `on_event`/`Event`.
- encoding come unit separata vs estensione della crypto (decisione fine).

## 9.1 L'unica decisione che resta a te: tool esterni mancanti

Le nuove unit usano tool che potrebbero non essere installati su Parrot
(`steghide`, `zsteg`, `foremost`, `zbarimg`, `volatility`, `radare2`…). A runtime
la unit **degrada sempre** a "non disponibile" per-tool (mai auto-installa). La
scelta è se, **durante lo sviluppo**, li **installo io** (via apt/gem, può servire
sudo) così le unit funzionano subito sulla tua macchina, oppure cablo le unit e
**lascio a te** l'installazione.

*(Decisi dall'utente in precedenza: **prima la UI**, poi le categorie → Fase 1 =
streaming + UI, Fase 2 = unit.)*

## 9.2 Esito della revisione v2 (tracciabilità)

Il builder ha sollevato 4 punti, tutti tecnici, risolti da me: **(1)** granularità
streaming → `tool_start` dal runner via `Ctx.emit`, findings per-unit (§7.1/§8);
**(2)** re-immissione artefatti → inline + helper decoder condiviso, ricorsione
profonda rinviata (§7.4.1/§8); **(3)** run concorrenti → una sola run attiva, SSE
bufferizzato per replay (§8); **(4)** annullamento → `task.cancel()` + runner che
uccide il sottoprocesso (§8). Note minori accolte: estendere `KNOWN_CATEGORIES` in
`report.py`; i test UI vanno in `tests/test_webui.py` (non `test_web.py`);
sanitizzare nome/dimensione dei file in upload.
