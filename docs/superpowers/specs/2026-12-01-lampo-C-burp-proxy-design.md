# Fase C — Handoff a Burp via proxy a monte — Design

**Data:** 2026-12-01
**Stato:** proposto (in attesa di approvazione)

## Intento e perché

lampo risolve CTF in modo deterministico; quando l'automazione non basta, il
giocatore passa a Burp per lavorare a mano. Oggi non c'è ponte: dopo una run
Burp è vuoto e va ricostruito tutto. La Fase C instrada il traffico HTTP di
lampo attraverso il proxy di Burp, così, finita la scansione, Burp ha già
**Proxy History** e **Sitemap** popolati con le richieste/risposte che lampo ha
fatto — pronte per Repeater/Intruder. Nessuna IA, nessuna azione nuova verso
l'esterno: cambia solo la strada del trasporto.

## Goal

- Knob globale per-run `proxy`, **default spento**: CLI `--proxy URL`; in GUI un
  campo testo + scorciatoia "via Burp" che precompila `127.0.0.1:8080`.
- Con proxy attivo, **ogni** tool HTTP di ricognizione/scansione/exploit passa
  per il proxy: whatweb, feroxbuster, nuclei, sqlmap, e tutte le chiamate curl
  di web_exploit (upload/webshell, probe del login, fetch autenticato).
- HTTPS attraverso il MITM di Burp continua a funzionare: dove il tool verifica
  il certificato (curl, feroxbuster) lampo aggiunge il flag "insecure" **solo**
  quando il proxy è attivo.
- Funziona con Burp **Community** (gratis) e Pro; vale anche per Caido o qualsiasi
  proxy intercettante HTTP sulla stessa interfaccia.
- Guardia: se `proxy` è impostato ma non raggiungibile, un messaggio chiaro
  ("proxy non raggiungibile — avvia Burp su host:porta") invece del fallimento
  silenzioso di ogni tool.

## Non-goal

- Avviare/lanciare Burp (opzione C del brainstorming, fuori scope).
- Esportare un file di superficie importabile (opzione B, eventuale extra futuro
  sopra ad A).
- Richiedere Burp Pro, la sua API o estensioni.
- Instradare il brute-force di hydra nel proxy.

## Anti-goal (cosa renderebbe fallita la feature anche se "funziona")

- **Hydra brute-force in Burp:** migliaia di POST di login quasi identici
  seppellirebbero la history utile. Hydra resta fuori dal proxy. I probe curl
  del login (singoli) ci passano: quelli sono utili, non rumore.
- **Comportamento diverso a proxy spento:** senza `--proxy` / campo vuoto, i
  comandi sono identici a oggi, bit per bit.
- **Determinismo/validazione indeboliti:** il proxy cambia solo il trasporto; un
  flag che torna via Burp resta "da TARGET" e la regola `source==TARGET` non
  cambia. Nessun auto-submit, nessuna azione distruttiva: invariato.
- **Dati che escono verso una destinazione nuova:** il proxy è locale e scelto
  dall'utente; nessun altro dato (target, credenziali) prende strade nuove.

## Vincoli (ereditati, globali lampo)

- Deterministico, nessuna IA nel percorso di risoluzione.
- Non distruttivo; agisce solo sul bersaglio fornito.
- Mai auto-submit del flag; flag validato solo se `source==TARGET`.
- TDD (RED→GREEN), suite intera verde a fine fase.
- Formato proxy: whatweb vuole `host:port` (senza schema); curl/feroxbuster/
  nuclei/sqlmap accettano l'URL `http://host:port`.

## Approcci considerati

- **A — Proxy a monte (SCELTO).** Un knob instrada tutti i tool HTTP via Burp.
  Massimo dinamismo, codice minimo, nessuna dipendenza da Burp Pro; Burp si
  ritrova tutto caricato. Costo: l'utente avvia Burp, e per HTTPS va gestito
  l'insecure.
- **B — Esporta superficie (scartato per ora).** File `.har`/richieste a fine
  run. Non cattura risposte reali e l'import pieno (sitemap) è comodo solo in
  Pro. Resta un possibile extra successivo sopra ad A.
- **C — Lancia Burp preconfigurato (scartato).** Dipende dalla CLI/project di
  Burp, limitata in Community; fragile e legato all'installazione.

## Il come (deciso)

1. **Config.** `RunConfig.proxy: str | None`. Valore reso canonico in
   `http://host:port` (aggiunge `http://` se manca lo schema e la porta `8080`
   se assente), normalizzato in `__post_init__`. CLI: `--proxy`.
   GUI: campo `#proxy` nella barra di lancio + checkbox "via Burp" che
   precompila `127.0.0.1:8080`. Web runner: `proxy` entra in `_RUN_OPT_KEYS` e
   viene passato a `RunConfig.for_level(...)`.
2. **Helper d'iniezione.** Funzione pura (`lampo/proxy.py`) che, dato `proxy` e
   il nome del tool, ritorna gli argomenti da appendere:
   - curl → `["-x", url, "-k"]`
   - feroxbuster → `["--proxy", url, "--insecure"]`
   - nuclei → `["-proxy", url]`
   - sqlmap → `["--proxy", url]`
   - whatweb → `["--proxy", hostport]` (schema tolto)
   - `proxy` None → `[]` per tutti (comando invariato).
   nuclei/sqlmap/whatweb non forzano la verifica TLS, quindi non ricevono flag
   insecure; solo curl e feroxbuster sì.
3. **Punti d'innesto.** web_probe (whatweb, feroxbuster, nuclei) e web_exploit
   (ogni `curl` di upload/webshell/probe/fetch, e sqlmap). Il comando
   brute-force di hydra **non** riceve il proxy.
4. **Guardia raggiungibilità.** Vive in `Engine.run` — il percorso condiviso che
   sia `cli.main` sia `RunManager` chiamano — così copre **CLI e GUI** e non
   blocca la risposta `/api/run`. Se `proxy` è impostato, all'avvio un tentativo
   di connessione TCP breve (timeout ~1s) a host:porta; se fallisce, emette via
   l'`_emit` esistente dell'engine un finding META "proxy non raggiungibile —
   avvia Burp su host:porta" e lo salva nello Store. La run prosegue comunque,
   così l'utente capisce subito perché i tool falliscono.

## Cosa resta al builder

- Appendere gli argomenti via helper vs. ritocco inline di ogni comando
  (l'helper è indicato).
- Forma esatta del finding della guardia (categoria e testo); la posizione è
  decisa: `Engine.run`.
- Collocazione del campo proxy nella barra di lancio della GUI (accanto al tier).

## Esito builder-check (2026-12-01)

Design giudicato "insolitamente completo" e buildabile com'è; tabella per-tool,
punti d'innesto e invariante off⇒identico verificati contro il codice reale.
Unica decisione aperta risolta qui: la guardia va in `Engine.run` (copre CLI+GUI,
non blocca l'API) — scelta dell'autore, non più aperta. Minori assorbiti:
canonicalizzazione in `__post_init__`, porta di default 8080, l'insicuro TLS solo
su curl/feroxbuster (nuclei/sqlmap/whatweb non forzano la verifica — testabile).
