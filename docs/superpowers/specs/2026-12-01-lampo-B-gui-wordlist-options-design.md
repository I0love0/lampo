# Design — lampo B: opzioni wordlist/intensità pilotabili dalla GUI (globali per-run)

Data: 2026-12-01 · Stato: bozza (in attesa di approvazione) · Autore: poldo (+ Claude)
Base: lampo su `main` dopo Fase A (wordlist configurabili). Granularità scelta: **A — globali per-run**.

---

## 1. Intento e perché

Dopo la Fase A il motore sa usare ruoli wordlist + tier + override, ma la **GUI non
lo espone**: manda solo opzioni globali (livello, cookie, header) e costruisce
l'indice wordlist lato server senza che tu possa scegliere nulla. La selezione
_quali_ unit lanciare esiste già ("Avvia selezionati"); manca il _come_ enumerano.

La Fase B porta nella GUI, **una volta per run**, due leve:
1. **tier** (small/medium/large, oppure "auto" = deciso dal livello);
2. **wordlist**: vedere i ruoli risolti, sovrascrivere il file di un ruolo, e
   **collegare una cartella** aggiuntiva (la richiesta "connetti la cartella wordlist").

Principi invariati: deterministico, nessuna IA, provenienza (i comandi portano il
path della lista usata), flag validato solo da TARGET.

## 2. Obiettivi

- **Tier globale per-run**: un knob che, se impostato, vince sul tier derivato dal
  livello in **tutte** le unit che scelgono una lista.
- **Override wordlist per-run**: `{ruolo: percorso}` applicati all'indice della run.
- **Cartelle extra per-run**: `[percorso, …]` aggiunte alle sorgenti dell'indice.
- **Endpoint di lettura** `GET /api/wordlists`: i ruoli con il file attualmente
  risolto e i tier disponibili, per popolare il pannello GUI.
- **GUI**: selettore tier nella barra + pannello "Wordlist" nella colonna laterale
  (ruolo → file corrente, campo override, campo "aggiungi cartella").
- **Parità CLI minima**: `--tier` (gli override/dir già coperti da `--wordlist-dir`
  e dal config toml della Fase A).

## 3. Non-obiettivi

- Niente opzioni **per-unit** (è l'eventuale fase successiva): le leve sono globali.
- Niente browser di filesystem nella GUI: l'utente incolla un percorso (file o dir).
- Niente modifica persistente del config toml dalla GUI: gli override valgono per la
  singola run (il toml resta la via per i default permanenti).
- Niente nuovi ruoli o liste: si espongono quelli della Fase A.

## 4. Anti-obiettivi

- Un tier/override che una unit ignora silenziosamente (deve valere ovunque si scelga
  una lista).
- Un percorso override/dir inesistente che rompe la run (va ignorato, come in Fase A).
- Perdere la provenienza: il comando deve sempre mostrare quale file è stato usato.

## 5. Vincoli

- Python 3.13; FastAPI già in uso; nessuna dipendenza nuova. JS vanilla (niente build).
- Test: endpoint via TestClient/funzione; unit via FakeRunner + indice fixture; il tier
  si verifica guardando il path nel comando emesso.

## 6. Design deciso (Opzione A)

### 6.1 `lampo/config.py`
- Nuovo campo `RunConfig.tier: str | None = None`.
- Nuovo metodo `wl_tier(self) -> str`: ritorna `self.tier` se valido
  (`small|medium|large`), altrimenti `"large"` a livello AGGRESSIVE, `"small"` altrove.
  (Centralizza la regola oggi duplicata/incoerente nelle unit.)

### 6.2 Unit — usano `ctx.config.wl_tier()`
- `WebProbeUnit` (web_probe.py:79): `get("web_dirs", ctx.config.wl_tier())`
  (oggi hardcoded `"small"`).
- `WebExploitUnit._cred_lists` (web_exploit.py): `tier = ctx.config.wl_tier()` al posto
  dell'inline `"large" if aggressive else "small"`. `usernames` resta `"small"`
  (shortlist adeguata; non è una leva utile).

### 6.3 `lampo/wordlists.py`
- `WordlistIndex.from_config(extra_dirs=None, config_path=None, extra_overrides=None)`:
  nuovo parametro `extra_overrides: dict[str,str] | None` applicato **dopo** il toml
  (vince sugli override del config), filtrando valori non-stringa. Nessun'altra modifica
  alla semantica di merge/override della Fase A.

### 6.4 `lampo/web/runner.py` — `RunManager.start`
- Legge da `opts`: `tier`, `wordlists` (dict ruolo→path), `wordlist_dirs` (lista).
- Costruisce l'indice con
  `WordlistIndex.from_config(extra_dirs=opts.get("wordlist_dirs"), extra_overrides=opts.get("wordlists"))`.
- Passa `tier=opts.get("tier")` a `RunConfig.for_level` (validato da `wl_tier`).

### 6.5 `lampo/web/app.py`
- `_RUN_OPT_KEYS` += `("tier", "wordlists", "wordlist_dirs")`.
- Nuovo `GET /api/wordlists`: costruisce `WordlistIndex.from_config()` e ritorna, per ogni
  ruolo in `ROLES`,
  `{"role": r, "file": str(best) | null, "tiers": [tier for tier in small/medium/large se get(r,tier) risolve]}`.

### 6.6 CLI `lampo/cli.py`
- `--tier {small,medium,large}` (default None) → `RunConfig.for_level(..., tier=ns.tier)`.

### 6.7 GUI (`index.html`, `app.js`, `style.css`)
- Barra: `<select id="tier">` con `auto` (default) / small / medium / large.
- Colonna laterale, nuovo pannello **Wordlist** sotto "Bersaglio":
  - campo "aggiungi cartella" (un percorso) → `wordlist_dirs`;
  - una riga per ruolo (da `/api/wordlists`): nome ruolo, file corrente (basename, con
    titolo = path pieno), input override (placeholder = file corrente). I tier disponibili
    sono mostrati come etichetta informativa.
- `collectOpts()` aggiunge: `tier` (se ≠ auto), `wordlists` (solo ruoli con override non
  vuoto), `wordlist_dirs` (se il campo è valorizzato).
- Caricamento: `loadWordlists()` chiama `/api/wordlists` all'avvio (come `loadUnits`).

## 7. Flusso dati

GUI `collectOpts` → `POST /api/run` body → `api_run` filtra `_RUN_OPT_KEYS` →
`RunManager.start` → `WordlistIndex.from_config(extra_dirs, extra_overrides)` +
`RunConfig(tier=…)` → le unit leggono `ctx.wordlists.get(role, ctx.config.wl_tier())`.

## 8. Decisioni che ho preso io (da verificare)

- Tier "auto" = nessun override (il livello decide), per non cambiare il comportamento
  di default di chi non tocca il selettore.
- Override e dir valgono **per-run**, non scritti nel toml.
- `usernames` non è una leva (resta shortlist); se la vuoi configurabile, dimmelo.
- `/api/wordlists` è sola lettura: niente scrittura di config dalla GUI.

## 9. Cosa resta al builder

- Layout/stile esatto del pannello Wordlist (coerente con la palette settoriale esistente).
- Esatta forma JSON di `/api/wordlists` e i test (TestClient).
- Fixture di test (SecLists finto) per verificare tier e override nei comandi.

## 9.1 Domande aperte
Nessuna bloccante. Se preferisci il pannello wordlist nella barra invece che nella
colonna laterale, o vuoi `usernames` configurabile, dimmelo; altrimenti procedo al piano.
