# Design — Risolutore CTF da riga di comando (nome provvisorio: **lampo**)

Data: 2026-12-01 · Stato: **APPROVATO** (utente, 2026-12-01) · Autore: poldo (+ Claude)

> **Default scelto: `--level solve`.** Da qui si passa alla stesura del piano di
> implementazione, poi al codice.

> Nome `lampo` = segnaposto (tema: velocità). Rinominabile in qualsiasi momento;
> non cambia nulla del design.

---

## 1. Intento e perché

Serve un tool da **riga di comando** per **risolvere challenge CTF** nelle
categorie **web, crypto e servizi**, che sia:

- **deterministico e senza IA visibile** — nessun messaggio, nessuna "chat", nessun
  output generato da un modello. L'IA, se mai, sta dietro, spenta di default e
  **muta** (vedi §7, "Aggancio nascosto");
- **veloce ed efficiente** — è il requisito di prima classe espresso dall'utente:
  il tool deve arrivare al flag (o a un passo concreto successivo) nel minor tempo
  possibile, non "prima o poi";
- **completamente documentato** — ogni risultato porta con sé *da dove viene*:
  tool usato, comando esatto, frammento di output grezzo, e perché è una scoperta
  o un flag. Un dato che non si trova resta **"non disponibile"**: non si inventa
  e non si deduce (regola presa da `ctfhive`).

**Perché ora.** L'utente ha già `smile`/`phantom`, ma usano un orchestratore a IA
(`backend/ai.py`, `cursed_agents`, blocco `[ai]`). Qui si vuole l'opposto: un
risolutore trasparente, riproducibile e rapido, costruito **da zero**, da cui si
capisce *come* la challenge è fatta e *come* è stata risolta.

**Cosa significa "risolvere".** Non solo enumerare: il tool tenta davvero di
**ottenere il flag** per le vie note e deterministiche (default/known-CVE,
cracking di hash, attacchi RSA/decoder a catena, credenziali di default, dump SQL
in modalità automatica sicura). Vedi §5 per la profondità di exploitation, che è
la decisione principale da confermare con l'utente.

---

## 2. Obiettivi

1. Un comando: `lampo <bersaglio>`; il bersaglio può essere un **IP/host**, una
   **URL**, o un **file/artefatto** (chiave PEM, hash, testo cifrato, archivio).
   Il tool riconosce da solo il tipo e sceglie la catena giusta.
2. Copre **web, crypto, servizi** usando i tool **già installati** su Parrot e le
   **wordlist reali** della macchina.
3. **Velocità**: parallelismo reale, scansione a due fasi (veloce prima, profonda
   dopo), uscita anticipata al primo flag, scheduling per priorità, cache e
   timeout ovunque (dettagli in §6).
4. **Provenienza totale**: ogni finding è `{valore, categoria, tool, comando
   esatto, riferimento output grezzo, motivazione, timestamp}`; output grezzi
   salvati su disco.
5. **Output a due livelli**: terminale conciso e live (cosa sta girando, cosa è
   stato trovato) + `report.md`/`report.json` finale con provenienza completa.
6. **Riproducibilità**: sessione ripartibile (`--resume`), niente rilanci di
   lavoro già fatto.
7. **Zero IA visibile.**

## 3. Non-obiettivi

- Non è un framework di pentest completo: niente takeover di dominio Active
  Directory, niente movimento laterale, niente post-exploitation avanzata. Fuori
  categoria rispetto a web/crypto/servizi.
- Non **crea** challenge e non è una piattaforma didattica.
- Non ha (per ora) una **web UI**: si lascia solo il "seam" per aggiungerla dopo.
- Non riusa il codice di `phantom`/`smile` (scelta dell'utente: tool nuovo). Se ne
  riprendono *le idee*, non i file.

## 4. Anti-obiettivi (fallimento anche se "funziona")

- **Inventare o dedurre risultati** senza provenienza. Se non c'è la prova, è
  "non disponibile".
- **Qualsiasi chiacchiera/IA** nell'esperienza d'uso (messaggi, spiegazioni
  generate, "sto pensando…").
- **Essere lento**: esecuzione seriale, riscansioni, attese inutili → è un difetto
  di progetto, non un dettaglio.
- Azioni **distruttive o rumorose** fuori dal bersaglio dato; nessun attacco verso
  host non indicati.

## 5. Vincoli (accertati sul PC, 2026-12-01)

- **SO**: Parrot Security 7.4; **Python 3.13**.
- **Tool presenti** (verificati con `command -v`): `nmap, ffuf, feroxbuster,
  gobuster, nuclei, sqlmap, hydra, john, hashcat, nikto, whatweb, wpscan, nc,
  openssl, go`.
- **Mancanti da gestire**: `searchsploit` (non installato → per le CVE ci si
  appoggia a **nuclei**, oppure si installa exploitdb); per la crypto mancano
  `pycryptodome` e `gmpy2` (presenti invece `sympy`, `pwntools`, `requests`).
  `RsaCtfTool` **non installato**.
- **Wordlist reali**: `/home/poldo/wordlists` (citata da phantom) **NON esiste**.
  Esistono: `/usr/share/wordlists/rockyou.txt` (134M, pronta) e **SecLists** in
  `/usr/share/seclists` (`Discovery/Web-Content`, `Discovery/DNS`, `Passwords`,
  `Usernames`, `Fuzzing`). Il tool **auto-indicizza** le cartelle esistenti, non
  assume percorsi fissi.
- **Formato flag configurabile** (default multi-formato: `flag{…}`, `HTB{…}`,
  `THM{…}`, regex personalizzabile). La rilevazione flag gira su *tutti* gli
  output.
- **Offline per la crypto**: niente servizi esterni obbligatori; gli attacchi
  crypto girano in locale.

## 6. Approcci considerati

- **A — CLI a plugin ("unit") con core come libreria.** *(scelto)* Un comando,
  detector → unit per categoria → runner concorrente → store con provenienza →
  report. Motore come libreria, così UI o aggancio AI si attaccano dopo senza
  riscrivere.
  *Pro:* risolutore utile subito, semplice, testabile, trasparente, e il più
  adatto al requisito velocità. *Contro:* nessuna schermata "live" web.
- **B — Backend + web UI stile `ctfhive`/`smile`** (FastAPI, SSE, Docker).
  Scartato per ora: molto più codice (server, stream, DB, isolamento) prima di
  avere un risolutore funzionante; la UX live non serve al requisito "velocità di
  risoluzione".
- **C — Orchestratore a "ricette" dichiarative** (solo TOML/YAML, niente plugin).
  Non adatto da solo: la crypto (RSA, catene di decoder) richiede codice vero.
  **Assorbito dentro A**: le parti web/servizi usano ricette dichiarative, la
  crypto usa unit in Python.

**Scelta: A**, con le ricette di C per web/servizi e il seam di B/AI per il futuro.

## 7. Design deciso

### 7.1 Modello di input e pipeline

```
lampo <bersaglio>            # IP/host | URL | file
   │
   ├─ DETECT   riconosce il tipo di bersaglio e la/e categoria/e
   ├─ PLAN     sceglie i playbook (ricette + unit) applicabili, ordinati per priorità
   ├─ RUN      esegue le unit in PARALLELO (pool limitato), in streaming
   ├─ COLLECT  raccoglie i finding con provenienza nello store
   ├─ FLAGS    applica la regex-flag a ogni output; early-exit quando trova
   └─ REPORT   terminale live + report.md/json + loot/ grezzi
```

- **IP/host** → catena **servizi** (nmap) e, se c'è 80/443/http, catena **web**.
- **URL** → catena **web**.
- **file** → "sniff" del tipo (PEM/chiave RSA, hash, base64/testo cifrato,
  archivio, immagine) → catena **crypto**/forense.

**Superficie CLI (decisa dopo revisione).** Oltre al bersaglio posizionale, la v1
accetta il **contesto** necessario alle challenge autenticate — altrimenti
sqlmap/ffuf/hydra sono ciechi sui login:

```
lampo <bersaglio> [--url U] [--port P] [--path /x] \
      [--cookie C] [--header "H: v"] [--creds user:pass] [--user U --passlist F] \
      [--flag-format 'HTB{.*}'] [--level safe|solve|aggressive] \
      [--max-time 600] [--resume DIR] [-o OUTDIR]
```

Tutto questo contesto confluisce in un oggetto `ctx` che ogni unit riceve in
`matches(ctx)`/`run(ctx)`.

### 7.2 Sistema a unit (plugin)

Interfaccia unica, auto-registrata:

```python
class BaseUnit:
    category: str          # "web" | "crypto" | "services"
    cost: int              # stima: 1=economico … 5=costoso  (per lo scheduler)
    def matches(ctx) -> int | None   # priorità se applicabile, altrimenti None
    async def run(ctx) -> list[Finding]
```

- `web/`: port→http probe (whatweb/nikto), content discovery
  (feroxbuster/ffuf/gobuster con tiering wordlist), nuclei (CVE/misconfig),
  sqlmap (auto sicuro), wpscan, LFI/XSS probe da wordlist.
- `services/`: nmap a due fasi, enumerazione per servizio (ssh/ftp/smb/…),
  credenziali di default, hydra mirato.
- `crypto/`: identificazione hash → john/hashcat; RSA (attacchi deterministici);
  encoding a catena (base64/hex/rot/… finché esce testo o flag); classici
  (XOR, Vigenère) con criteri deterministici.

Le ricette dichiarative (`recipes/*.toml`) mappano `porta/servizio/tipo-file →
comandi`, così estendere web/servizi non richiede scrivere Python.

### 7.3 Meccanismi di VELOCITÀ (requisito centrale)

1. **Concorrenza**: runner asyncio con pool limitato; unit e tool indipendenti
   girano in parallelo (modello boss/worker, ispirato a Katana).
2. **Due fasi di scansione**: nmap **veloce** (`-T4 -F --open -sV`) sblocca subito
   le unit web/servizi; il `-p-` completo prosegue in background e aggiunge
   risultati man mano (streaming, non "aspetta la fine").
3. **Uscita anticipata**: appena un output combacia con la regex-flag, il tool
   **ferma** il lavoro costoso ancora in volo e porta su il flag con la sua prova.
4. **Scheduling per priorità/costo**: prima i controlli economici e ad alto resa
   (default creds, CVE note via nuclei, dir comuni), poi quelli costosi
   (brute force lunghi, wordlist grandi).
5. **Wordlist a scaglioni**: piccola → grande (quick win prima), indice
   auto-costruito delle cartelle esistenti.
6. **Cache e idempotenza**: output dei tool in cache per `(tool, args, bersaglio)`;
   sessione ripartibile (`--resume`), niente rilanci.
7. **Timeout ovunque**: ogni tool ha un limite; se sfora, si uccide e si prosegue.
8. **Budget globale di concorrenza + gentilezza** *(deciso dopo revisione)*: oltre
   al pool di unit c'è un tetto di concorrenza *verso il singolo bersaglio*, legato
   a `--level` (safe = cauto, solve = default equilibrato, aggressive = massimo).
   Serve a non mettere in ginocchio una macchina CTF condivisa né farsi rate-bannare.
9. **Tempo: report "anytime" + deadline opzionale** *(deciso dopo revisione)*: il
   report è sempre incrementale (il meglio-finora è valido in ogni momento); con
   `--max-time T` la run si ferma a T e consegna quello che ha. Senza `--max-time`
   prosegue finché c'è lavoro utile, ma early-exit e timeout restano attivi.

### 7.4 Provenienza e output

- **Store**: SQLite per sessione (`reports/<bersaglio>/session.db`), output grezzi
  in `reports/<bersaglio>/loot/`.
- **Finding**: `{valore, categoria, tool, comando_esatto, output_ref, motivo,
  ts}`. Niente provenienza ⇒ non entra.
- **Terminale**: conciso, con `rich`; mostra cosa gira e i finding appena atterrano
  (questa è la "documentazione di come è stato risolto", in diretta).
- **Report finale**: `report.md` leggibile + `report.json` per riuso.

### 7.5 Flag (validazione ed early-exit — chiarito dopo revisione)

- Regex configurabile (default multi-formato; `--flag-format` la sovrascrive).
- **Anti-falso-positivo** (punto critico del revisore): un match di formato non basta.
  Un flag è "candidato valido" solo se:
  1. compare in **output del bersaglio o nel loot** (risposta HTTP, file scaricato,
     stdout di un attacco) — **mai** se proviene da un *nostro input* (payload di una
     wordlist, esempio dentro un template nuclei, segnaposto nell'output di sqlmap);
  2. passa la regex-flag.
  I match che non rispettano (1) vengono **evidenziati come "possibile flag"** ma
  **non** innescano l'early-exit.
- **Early-exit**: solo un flag *validato* ferma il lavoro **costoso** ancora in volo
  (la cancellazione è cooperativa); il lavoro economico già quasi finito può chiudere.
- **"Risolto" = primo flag validato** (default). Coerente con le categorie
  web/crypto/servizi (tipicamente un flag) e con il non-obiettivo privesc (niente
  caccia a `root.txt`). Se una challenge ne ha più d'uno, i flag extra trovati dal
  lavoro economico vengono comunque raccolti e messi nel report.
- **auto-submit** su piattaforme (CTFd/rCTF): seam per dopo.

### 7.6 Aggancio nascosto (IA, opzionale)

- Un solo modulo `core/assist.py` con implementazione **no-op** di default. Acceso
  **solo** da una variabile d'ambiente/flag esplicita; **non emette alcun messaggio**
  all'utente; usato al più come *riordino* di ultima risorsa, mai come cancello che
  blocca un risultato deterministico. Esattamente il modello di `app/extract/llm.py`
  in `ctfhive`.

### 7.7 Stack e struttura

- **Stack**: Python 3.13, `asyncio`, `rich` (terminale), `sqlite3` (stdlib),
  wrapper subprocess; `pytest` per i test. **Nessun server.**
- **Dipendenze nuove da mettere**: `pycryptodome`, `gmpy2` (crypto); opzionale
  `exploitdb`/`searchsploit`. RSA: in casa con pycryptodome/gmpy2/sympy *oppure*
  wrapper a `RsaCtfTool` da installare (da decidere dal builder).
- **Layout**:
  ```
  lampo/
    cli.py                 # entry point
    core/  runner.py session.py store.py wordlists.py provenance.py flags.py assist.py
    units/ web/  crypto/  services/
    recipes/ *.toml        # ricette dichiarative web/servizi
    reports/               # sessioni (db + loot + report)
    tests/
    docs/
  ```

### 7.8 Mappa delle ispirazioni (richiesta dall'utente)

- **AutoRecon** → enumerazione *triggerata dal servizio* + opzione "non exploitare
  di default"; disciplina di non far danni.
- **Katana** → interfaccia a unit + auto-detect della categoria + concorrenza
  boss/worker.
- **RsaCtfTool / FeatherDuster** → attacchi della unit crypto.
- **ctfhive** → regola di provenienza + seam `llm.py` muto + report chiari.
- **smile/phantom** → l'idea del WordlistManager e dei wrapper tool (riscritti
  puliti, non importati).

## 8. Decisioni che ho preso io (da verificare se non ti tornano)

- **Python 3.13** come linguaggio (è lo stack dell'ecosistema e dei tool).
- **Input unico** che accetta IP/URL/file con auto-detect.
- **Default creds, cracking, attacchi crypto e nuclei** sono considerati
  "risoluzione deterministica" e vengono eseguiti; exploitation più invasiva →
  vedi §9.1.
- **Wordlist**: auto-indicizzazione di `/usr/share/seclists` e
  `/usr/share/wordlists`, non percorsi fissi.
- **Contesto in CLI**: la v1 accetta `--cookie/--header/--creds/--port/--path/--url`
  ecc. (challenge autenticate altrimenti irrisolvibili). *(scelta post-revisione)*
- **Validazione flag**: un flag conta solo se viene dal bersaglio/loot, non dai nostri
  input; solo un flag *validato* fa early-exit. *(scelta post-revisione)*
- **Tempo**: report sempre incrementale + `--max-time` opzionale. *(post-revisione)*
- **Carico sul bersaglio**: concorrenza globale limitata e regolata da `--level`.
  *(post-revisione)*
- **Ambito bersagli**: **entrambi** (macchine remote *e* file offline). *(era §9.1.2)*
- **Autorizzazione**: si assume che i bersagli siano lab/CTF autorizzati; per un IP
  **pubblico** il tool mostra una conferma di una riga prima di partire, ma **non**
  blocca in modo rigido. *(era §9.1.3)*
- Nome `lampo` provvisorio.

## 9. Cosa resta al builder

- Lista esatta delle unit v1 per categoria e tuning dei flag dei tool.
- Schema preciso delle ricette `recipes/*.toml`.
- Template del `report.md` e fixture di test.
- Scelta finale RSA: implementazione in casa vs wrapper a `RsaCtfTool`.

## 9.1 L'unica decisione che resta a te: **profondità di default** (`--level`)

L'invasività è un unico pomello `--level`, che regola anche quanto forte si colpisce
il bersaglio. Resta da fissare il **default**:

- **`safe`** — enum completo + auto-solve non invasivo: crypto (RSA, decoder, hash
  cracking locale), rilevazione CVE con nuclei, credenziali di default *provate* ma
  niente brute massiccio, niente dump. L'exploit vero lo lanci tu su indicazione.
- **`solve`** *(default consigliato)* — come `safe` **+** sqlmap in automatico,
  hydra mirato con wordlist a scaglioni, sfruttamento di vie **note e deterministiche**
  (LFI→RCE note, upload, CVE note) fino al flag. Niente di distruttivo (no
  cancellazioni, no DoS).
- **`aggressive`** — come `solve` + brute force estesi, tutti i payload, massima
  parallelizzazione: più rumoroso, più lento, rischio ban.

In tutti i casi: niente azioni distruttive, niente bersagli diversi da quello dato.

## 9.2 Esito della revisione (tracciabilità)

Il builder indipendente ha sollevato 4 punti. Risolti così: **(1)** validazione flag
+ semantica early-exit → §7.5; **(2)** contesto/auth in CLI → §7.1 + §8; **(3)**
budget di tempo/report anytime → §7.3.9; **(4)** concorrenza/gentilezza verso il
bersaglio → §7.3.8 via `--level`. L'unico che ho lasciato a te (profondità di
default) è §9.1.
