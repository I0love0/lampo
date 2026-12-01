# Design — lampo GUI v2: HUD a sezioni con run selettiva

Data: 2026-12-01 · Stato: bozza (in attesa di approvazione) · Autore: poldo (+ Claude)
Base: lampo su `main`. Riferimento di stile: `smile/web/index.html` (HUD "command center").

---

## 1. Intento e perché

La GUI attuale fa **solo la run automatica completa** ed e' una pagina semplice.
L'utente la vuole:
- **a sezioni per categoria** e con una **grafica piu' viva** (stile HUD di `smile`),
- ma soprattutto **piu' gestibile**: oltre all'auto, poter **scegliere azioni
  singole** (es. "web enumeration", "sqlmap", "stego LSB") e lanciare **solo quelle**.

Scelte dell'utente: **azioni singole raggruppate per categoria**; **identita' grafica
di lampo** (stesso *stile* HUD di smile — schermo pieno, sezioni, animazioni — ma
con palette/nome di lampo, **non** il giallo di smile).

Il motore e' gia' a unit: "azione singola" = eseguire una **unit** scelta. Si
aggiunge al backend la **lista delle unit** e la **run selettiva**; la pagina
diventa una HUD a sezioni con auto **+** manuale.

## 2. Obiettivi

1. **Backend — elenco unit**: `GET /api/units` → `[{name, category, label,
   description, cost}]` (da `discover()`), per costruire le sezioni.
2. **Backend — run selettiva**: `POST /api/run` accetta `units` (lista di nomi);
   se presente, il motore esegue **solo** quelle unit (forzate anche se il loro
   `matches` sarebbe None, perche' e' una scelta esplicita); se assente = auto
   (comportamento attuale).
3. **Frontend — HUD a schermo pieno** (identita' lampo):
   - **sezioni = categorie** (crypto, encoding, web, services, stego, forensics,
     binary); ogni unit e' una **card/chip selezionabile** (nome + descrizione);
   - barra bersaglio + opzioni (livello, flag-format, contesto auth, max-time);
   - due azioni: **Avvia tutto (auto)** e **Avvia selezionati**;
   - **live** via SSE (log + "quale comando gira"), **banner flag**, **tabella
     provenienza**, **Annulla**;
   - stati animati (idle / scanning / flag) e micro-animazioni, in stile HUD.
4. La run automatica resta invariata (selezione vuota ⇒ tutte le applicabili).

## 3. Non-obiettivi

- Niente **form di personalizzazione per-unit** (opzioni restano globali in questa
  versione; per-unit in seguito).
- Niente terminale SSH / agente / note di smile (fuori scope).
- Niente IA. Niente auto-submit dalla GUI (resta CLI).

## 4. Anti-obiettivi

- Perdere la run automatica o la provenienza/annullamento gia' presenti.
- Una HUD che non e' responsive o che blocca su scansioni lunghe (resta streaming).
- Copiare l'identita' di smile (giallo/nome): lampo ha la sua.

## 5. Vincoli

- Python 3.13; FastAPI/SSE gia' presenti; frontend **vanilla** (niente framework).
- Test deterministici: endpoint via TestClient; la run selettiva provata con un
  bersaglio blob (crypto) e una unit scelta. Il **look** e' in gran parte manuale
  (prototipo da guardare), i test fissano wiring e selettivita'.

## 6. Approcci considerati

- **A — nuova pagina HUD sopra gli stessi endpoint + 2 aggiunte backend**
  (`/api/units`, `units` in `/api/run`) *(scelto)*: riusa motore/RunManager/SSE;
  cambia la pagina e due endpoint.
- **B — riscrivere il backend in stile smile** (websocket `/ws/run`, moduli,
  profili): scartato, e' molto piu' lavoro e il nostro SSE/RunManager gia' basta.

## 7. Design deciso

### 7.1 Backend

- `BaseUnit` acquisisce due attributi di classe opzionali: `label` (nome leggibile,
  es. "Web enumeration") e `description` (una riga); default derivati da
  classe/categoria. Ogni unit li valorizza.
- `GET /api/units` → lista ordinata per categoria, da `discover()`.
- `RunManager.start(target, opts)` accetta `opts["units"]` (lista di nomi). Il
  motore: con `units` → esegue quelle (priorita' forzata, bypass `matches`);
  senza → `applicable()`. Early-exit, provenienza, SSE invariati.

### 7.2 Frontend (HUD, identita' lampo)

- Layout a schermo pieno, pannelli: **sinistra** = bersaglio + stato + flag;
  **centro** = sezioni per categoria con le unit selezionabili + barra azioni
  (Avvia tutto / Avvia selezionati / Annulla); **destra** = log live + provenienza.
- Caricamento: `GET /api/units` costruisce le sezioni. Selezione = toggle sulle card.
  "Avvia selezionati" → `POST /api/run {target, units:[...], opzioni}` → `EventSource`.
- **Identita' lampo**: palette propria (accenti elettrici su fondo scuro), font
  display + mono, micro-animazioni di stato; nessun elemento di branding di smile.
- Realizzazione del look con la skill **frontend-design**; ti mostro un **prototipo**
  nel browser e iteriamo.

### 7.3 Invariati

Motore, provenienza, flag-validation, SSE/RunManager (solo esteso con `units`),
la CLI e tutte le unit.

## 8. Decisioni che ho preso io (da verificare)

- **Run selettiva forza** le unit scelte (le esegue anche se `matches` sarebbe None).
- Opzioni **globali** (non per-unit) in questa versione.
- Identita' lampo **nuova** nello stile HUD (ti mostro il prototipo).
- Auto-submit resta **CLI** (non in GUI).

## 9. Cosa resta al builder

- Palette/typografia esatte e le animazioni (prototipo + frontend-design).
- Testo di `label`/`description` per unit.
- Layout responsive preciso dei pannelli.

## 9.1 Domande aperte per l'utente

Nessuna bloccante (granularita' e identita' gia' scelte). Procedo al piano appena
approvi; il look lo rifiniamo sul prototipo.
