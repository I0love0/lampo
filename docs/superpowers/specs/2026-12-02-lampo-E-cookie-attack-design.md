# Fase E — Attacco ai cookie di sessione (tampering + SQLi) — Design

**Data:** 2026-12-02
**Stato:** proposto (in attesa di approvazione)

## Intento e perché

lampo risolve CTF in modo deterministico. Oggi l'unit web sa bruteforzare un
login e, con credenziali valide o un cookie passato via `--cookie`, scaricare
l'area autenticata e cercare il flag; ma **non sa procurarsi una sessione da sé
né attaccare il token di sessione**. Validando lampo su una challenge reale
(olicyber "snack shenanigans") il flag si otteneva così: registrare un account,
loggarsi, notare che il cookie `login` = base64 di `{"ID":n}` **non è firmato**,
e iniettare SQL nell'ID (`SELECT username FROM users WHERE id=<ID-dal-cookie>`,
UNION a 1 colonna riflessa in "Welcome X!") per leggere `here_is_the_flag.flag`.
lampo ha mancato tutta la catena. La Fase E colma il gap con una unit
deterministica che ottiene una sessione, riconosce un token non firmato e lo
attacca (impersonazione + SQLi-nel-cookie).

## Goal

- Nuova unit isolata `CookieAttackUnit` in `lampo/units/cookie_attack.py`,
  `category="web"`, **costosa** (cost ≥ COSTLY: annullabile su flag/deadline),
  attiva a `solve`/`aggressive` su target web.
- Modulo **puro** `lampo/token.py` per decodifica/ispezione/rigenerazione del token:
  - `decode_token(value) -> Token | None`: catena url-decode → base64
    (std/urlsafe, padding tollerato) → JSON; riconosce i JWT (3 segmenti
    separati da `.`) e li marca **firmati**.
  - `encode_token(obj, token) -> str`: rigenera il valore del cookie invertendo
    la catena dopo aver mutato un campo.
  - `int_fields(obj) -> list[...]`: individua i campi numerici (es. `ID`),
    bersaglio di tampering/injection.
- **Acquisizione sessione** (via `curl` attraverso `ctx.runner`, così proxy di
  Fase C + timeout/kill di `runner.py` valgono):
  - se `ctx.config.cookie` è fornito → usalo;
  - altrimenti: scarica la landing, trova il form di login (riusa
    `_parse_login_form` di `web_exploit`); se c'è un form/elemento di
    **registrazione**, registra **un** account usa-e-getta (user/pass casuali),
    fa login, cattura il `Set-Cookie`; l'endpoint autenticato è il redirect
    `Location` del login (es. `home.php`).
- **Finding "token non firmato"**: se il cookie di sessione decodifica a una
  struttura non firmata → nota `web` informativa (non un flag).
- **Attacco 1 — tampering/impersonazione (BOLA):** per ogni campo intero prova
  valori candidati (1..N e intorno al baseline), rigenera il cookie, scarica
  l'endpoint, fa il diff rispetto al baseline e al "non loggato"; una risposta
  autenticata diversa → `harvest_flags` + nota di accesso ad altri utenti.
- **Attacco 2 — SQLi nel cookie (riflessa, deterministica):** per ogni campo
  inietta nel valore; conferma con **boolean** (`v AND 1=1` vs `v AND 1=2` →
  output riflesso diverso); trova la riflessione con `-1 UNION SELECT <marker>`
  (prova 1..k colonne); estrae da `information_schema` (tabelle/colonne) e poi
  fa il dump; `harvest_flags` su ogni valore riflesso (`source==TARGET` valida
  `flag{...}`).

## Non-goal

- SQLi **blind/time-based** (v1 solo riflessa + boolean).
- Crackare il segreto di un JWT o attacchi sulla firma (`alg=none`, ecc.): un
  token **firmato** viene solo segnalato, non attaccato (estensione futura).
- Logica applicativa oltre `register → login → una pagina autenticata`.
- Toccare la GUI (eventuale esposizione nel pass UX successivo).
- IA.

## Anti-goal (cosa renderebbe fallita la feature anche se "funziona")

- **Scrivere sul target oltre il necessario:** UNA sola registrazione
  usa-e-getta; attacchi di **sola lettura** (GET). Nessuna cancellazione o
  modifica di dati, nessun bruteforce massivo.
- **Falsi flag:** un flag conta solo se `source==TARGET` via `harvest_flags`;
  invariato.
- **Rumore:** niente auto-submit; attacchi limitati con payload **fissi**
  (nessun fuzzing massivo che seppellirebbe il target o la history).
- **Rompere unit esistenti:** nuova unit isolata; nessuna modifica a
  `WebExploit`/`WebProbe` (al più si riusano loro helper puri come
  `_parse_login_form`).

## Vincoli (globali lampo)

- Deterministico, niente IA nel percorso di risoluzione.
- Non distruttivo; agisce solo sul bersaglio dato; mai auto-submit del flag;
  `source==TARGET` invariato.
- TDD (RED→GREEN), suite intera verde a fine fase.
- Commit: `Co-Authored-By: Claude Opus 4.8 <noreply@anthropic.com>`.

## Approcci considerati

- **A — nuova unit `CookieAttack` completa e deterministica (SCELTO).** Copre la
  catena end-to-end (acquisizione → analisi → tampering + SQLi) con motore
  nostro. Isolata e testabile. Costo: le parti euristiche (auto-registrazione,
  individuazione della pagina che riflette). *Scelta dell'utente: includere
  l'auto-registrazione, cioè lampo che crea un account usa-e-getta sul target.*
- **B — probe SQLi-nel-cookie minimale, senza auto-registrazione (scartato).**
  Più sicuro e piccolo, ma non risolve in autonomia una challenge come questa
  (richiederebbe un cookie già fornito).
- **C — estendere `WebExploit` (scartato).** Riuso massimo del plumbing di
  login, ma `WebExploit` è già grande, accoppia responsabilità ed è più
  difficile testare in isolamento.

Motore SQLi: **nostro, boolean + UNION** (coerente col principio no-IA, controllo
pieno) invece di delegare a sqlmap con `--cookie`.

## Il come (deciso)

1. `lampo/token.py` (puro): `Token` (oggetto decodificato + catena di codifica +
   `signed: bool`), `decode_token`, `encode_token`, `int_fields`, `set_field`.
2. `lampo/units/cookie_attack.py`: `CookieAttackUnit(BaseUnit)` con
   `category="web"`, `cost` alto, `matches` (web + solve/aggressive), `run`:
   - acquisizione sessione (curl `-i` per leggere `Set-Cookie`/`Location`;
     `--cookie` per inviare);
   - decode + finding token-non-firmato;
   - attacco tampering, poi attacco SQLi; raccolta findings + `harvest_flags`.
3. Registrazione dell'unit in `_UNIT_MODULES` (`lampo/units/__init__.py`).
4. Richieste HTTP via `ctx.runner.run(["curl", ...], timeout=...)` con
   `proxy_args("curl", ctx.config.proxy)` (coerenza con Fase C).

## Cosa resta al builder

- Collocazione esatta di payload/range (documentata nei test): set boolean,
  marker UNION, range dell'ID tampering, numero di colonne provato.
- Euristica di rilevamento del form/elemento di **registrazione** (link o azione
  `register`/`signup`, oppure form con due campi password).
- Come individuare la **riflessione** nell'HTML autenticato (marker univoco
  cercato nella risposta; tolleranza a maiuscole/spazi).
- Eventuale **micro-retry** su risposta vuota (il target reale era
  intermittente) — opzionale, scelta del builder.
- Struttura esatta di `Token` e firma di `encode_token`/`decode_token`.

## Testing

- `token.py`: test puri — decode `eyJJRCI6NzN9` → `{"ID":73}`; round-trip
  `encode_token(set_field(obj,"ID",1))`; `int_fields` trova `ID`; un JWT
  (`h.p.s`) è riconosciuto `signed=True` e non attaccato.
- unit: `FakeRunner` con `match` (substring del comando → output) per simulare:
  landing con form login+register, register `200`, login `302` con
  `Set-Cookie: login=<b64>` e `Location: home.php`, pagina autenticata che
  riflette l'ID, endpoint UNION-iniettabile che riflette il flag; assert che
  l'unit emetta il finding flag e che faccia **una sola** registrazione.

## Chiarimenti dal builder-check (decisi dall'autore)

- **Modello cookie = multi-cookie consapevole.** La sessione può impostare più
  cookie (es. `PHPSESSID` + `login`). La unit cattura e conserva l'**intero jar**
  (tutti i `Set-Cookie`) e lo re-invia **per intero** a ogni richiesta d'attacco,
  così non si perde l'ancora di sessione. Il cookie **bersaglio** da
  decodificare/manomettere/iniettare è quello il cui valore `decode_token` parsa
  a una struttura (JSON/JWT); se più d'uno decodifica, si preferisce quello con
  un campo intero tipo `id`. Il finding "token non firmato" e gli attacchi si
  applicano **solo** ai cookie decodificabili e non firmati (un cookie di
  consenso JSON qualsiasi non fa partire attacchi se non ha un campo
  iniettabile/manomettibile). Una stringa `--cookie` multi-cookie
  (`a=1; login=...`) è gestita allo stesso modo.
- **Endpoint nel ramo "cookie fornito".** Senza login non c'è `Location`: si
  attacca `_base_url(ctx)` (base URL + `config.path`), la stessa convenzione di
  `web_probe`/`web_exploit`. Contratto d'uso: con `--cookie` l'utente punta
  `--url`/`--path` alla pagina autenticata che riflette il dato.
- **Dettagli assorbiti (coerenti coi sibling):** cost **4** (come `WebExploit`,
  ≥ `COSTLY`=3 → annullabile su flag/deadline); `matches` → `None` a SAFE,
  priorità alta su URL/`config.url`; curl `-i` **senza** `-L` per leggere
  `Set-Cookie`/`Location` dal 302; attacchi in **GET**; estrazione via
  `information_schema` (nessun `LOAD_FILE`/lettura file); `config.header` e
  basic-auth da `config.creds` iniettati come in `web_probe` (additivo).

## Esito builder-check

Revisione indipendente (subagent fresco) del 2026-12-02: documento giudicato
molto dettagliato e buildabile, con quasi tutte le scelte dure già delegate al
builder. Due punti aperti, entrambi risolti sopra in "Chiarimenti dal
builder-check": (1) modello cookie singolo vs multi → deciso **multi-cookie
consapevole**; (2) endpoint nel ramo `--cookie` → deciso **`_base_url(ctx)`**.
Nessuna domanda è rimasta da girare all'utente.
