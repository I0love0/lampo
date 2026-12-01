# Fase D — Handoff ai tool di categoria — Design

**Data:** 2026-12-01
**Stato:** proposto (esecuzione autonoma autorizzata)

## Intento e perché

Quando lampo non risolve in automatico, il giocatore continua a mano nel tool
giusto per la categoria. La Fase C ha fatto il ponte web→Burp; la Fase D
generalizza: a fine run, per ogni categoria pertinente, lampo suggerisce il
prossimo passo manuale nel tool specialista, col materiale già pronto dove
possibile (URL CyberChef precaricato, comando per Ghidra/Wireshark).
Deterministico, nessun lancio automatico di app, nessuna IA: solo un
suggerimento riproducibile nel report.

## Goal

- Modulo puro `lampo/handoff.py` che, dato lo store + il target, produce i
  suggerimenti di handoff per le categorie toccate dalla run e **senza** flag
  validato.
- Mappa categoria → tool:
  - **crypto, encoding → CyberChef**: URL
    `https://gchq.github.io/CyberChef/#input=<b64url>` con l'input precaricato
    (il blob target o la finding di categoria più pertinente), input troncato.
  - **binary → Ghidra/radare2**: comando `ghidra <file>` (+ alternativa `r2 -A <file>`).
  - **forensics → Wireshark/Autopsy**: `wireshark <file>` per pcap, altrimenti
    `binwalk -e <file>`.
  - **stego → toolkit stego**: `zsteg -a <file>` / `stegsolve <file>`.
  - **web → Burp (Fase C)**: "instrada la run con `--proxy http://127.0.0.1:8080`".
- Render nel report (`Reporter`, `report.py`): sezione "Prossimi passi manuali"
  con una riga per categoria pertinente. Compare **sia** nel report CLI **sia**
  in quello web (è lo stesso Reporter) — quindi niente modifiche a cli.py o alla
  GUI.

## Non-goal

- Lanciare automaticamente app esterne (non distruttivo: solo suggerimenti).
- Toccare la GUI (i bottoni di handoff arrivano nel pass UX successivo).
- Toccare `cli.py` / `web/app.py` / i file della Fase C: il render passa solo da
  `Reporter`, così non c'è conflitto con la Fase C in parallelo.
- IA.

## Anti-goal

- Precaricare in CyberChef un flag già trovato, o dati enormi (URL ingestibile):
  si handoffa una categoria **solo se non ha un flag validato**, e l'input
  CyberChef si tronca a una soglia (≈4 KB).
- Suggerire un tool per una categoria non pertinente alla run: si emette handoff
  solo per le categorie realmente presenti nei findings dello store.
- Rompere il report esistente: la sezione è **aggiuntiva** e assente se non ci
  sono handoff.

## Vincoli (globali lampo)

- Deterministico, nessuna IA; non distruttivo; solo il bersaglio dato.
- Mai auto-submit; `source==TARGET` invariato.
- TDD (RED→GREEN), suite intera verde.
- **Confini di file (parallelo con Fase C):** modificare SOLO `lampo/handoff.py`
  (nuovo), `lampo/report.py`, e i relativi test. Nessun altro file.
- Commit: `Co-Authored-By: Claude Opus 4.8 <noreply@anthropic.com>`.

## Il come (deciso)

1. `lampo/handoff.py`:
   - `@dataclass Handoff: category: str; tool: str; hint: str; url: str|None=None; command: str|None=None`.
   - `cyberchef_url(data: str, limit: int = 4096) -> str`: b64url dell'input
     troncato a `limit`.
   - `handoffs(store, target) -> list[Handoff]`: per ogni categoria presente nei
     findings dello store e **senza** una finding di categoria `flag`, costruisce
     il relativo `Handoff` dalla mappa. Ordine stabile (ordine mappa).
2. `report.py`: `Reporter.write` aggiunge in coda al markdown la sezione
   "## Prossimi passi manuali" elencando `handoffs(store, target)` (una riga per
   handoff: tool + hint + url/comando). Nessuna sezione se la lista è vuota.

## Cosa resta al builder

- Formato esatto delle righe md della sezione.
- Come il Reporter accede al target (parametro esistente o store): leggere
  `report.py` e usare ciò che già riceve.
- Fonte dell'input CyberChef per crypto/encoding (blob target vs. prima finding
  della categoria): scelta del builder, documentata nel test.
