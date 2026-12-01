# lampo v2 — Fase 2: nuove categorie (stego/forensics/encoding/binary) — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Allargare lampo a "quasi tutti" i tipi di challenge aggiungendo quattro unit — steganografia, forensics, encoding/misc, binary/reversing (assistito) — più le fondamenta che condividono. La CLI e la GUI (già fatte) le mostrano senza modifiche.

**Architecture:** Ogni categoria è una `BaseUnit` registrata, selezionata dal tipo di bersaglio/file. La catena di decoder (oggi dentro `crypto_decoders.py`) viene estratta in un helper condiviso riusato da encoding/stego/forensics; gli artefatti estratti (blob steghide, file carvati) vengono ri-processati **inline** nella unit che li estrae. `detect_file_kind` impara immagini/audio/pcap/ELF. Nessuna modifica al contratto del motore o delle unit esistenti.

**Tech Stack:** Python 3.13; tool esterni (exiftool/binwalk/foremost/tshark/steghide/zsteg/radare2/checksec/zbarimg) via `ToolRunner`; `Pillow` per LSB; pure-python per base58/base85/morse. Test con pytest + FakeRunner (già in `tests/conftest.py`).

**Spec:** `docs/superpowers/specs/2026-12-01-lampo-v2-webui-categories-design.md` (§7.3, §7.4, §7.4.1)

## Global Constraints

- **Python 3.13**; riuso del motore; le nuove unit sono plugin. L'unico tocco "centrale" ammesso: estendere `detect_file_kind` (detect.py), `_UNIT_MODULES` (units/__init__.py) e `KNOWN_CATEGORIES` (report.py).
- **Installazione tool mancanti durante lo sviluppo** (autorizzata dall'utente; apt/gem, può servire sudo): `steghide`, `radare2`, `checksec`, `zbar-tools` (zbarimg) via apt; `zsteg` via gem. Già presenti: `exiftool, binwalk, foremost, tshark, nm, file, strings, xxd, unzip`, `Pillow`, `pwntools`.
- **A runtime ogni unit degrada per-tool** a un finding "non disponibile" (categoria META) e prosegue; **mai auto-installa**.
- **binary/reversing = triage assistito**: raccoglie info ed eventuali flag nelle stringhe; **non** sfrutta.
- **Provenienza + guard anti-falso-positivo invariati**: i flag dagli output passano per `validated_flags_from_output` (escludono le stringhe echeggiate dai nostri input).
- **Nessuna IA visibile.** base58 implementato in casa (niente nuova dipendenza).

## Review Focus

- **Tool mancante** (steghide/zsteg/radare2/zbarimg/checksec) → unit degrada "non disponibile", nessun crash → test di ogni unit con FakeRunner(missing=True).
- **File tipo non riconosciuto/corrotto** → `detect_file_kind`→UNKNOWN, la unit non va in crash → Task 2 + unit.
- **Flag dentro un artefatto estratto** (blob steghide, file carvato, QR) → trovato e validato (sorgente TARGET), mai da nostro input → Task 4/5.
- **Annidamento 1–2 livelli** (es. base64 dentro l'output di `strings`) → l'helper decoder lo sbuccia → Task 3/4.
- **Binary** → nessun tentativo di exploit; solo info + flag nelle stringhe → Task 6 (il test verifica che non si lanciano exploit, solo i tool di triage).

---

### Task 1: Helper decoder condiviso

**Files:**
- Create: `lampo/decoders.py`
- Modify: `lampo/units/crypto_decoders.py` (usa l'helper)
- Test: `tests/test_decoders.py`

**Interfaces:**
- Produces: `decode_chain(text: str, flag_matcher, max_depth=16) -> tuple[str|None, list[str]]` — sbuccia base64/base32/hex/url/rot13 finché emerge un flag validato (ritorna `(flag, catena)`) o non c'è progresso (ritorna `(None, catena)`). `DECODERS` esportato.

- [ ] **Step 1: Write the failing test** — `decode_chain(double_b64("flag{x}"), FlagMatcher(...))` ritorna `("flag{x}", [...])`; testo senza flag → `(None, ...)`.
- [ ] **Step 2: Run it, verify it fails** → FAIL.
- [ ] **Step 3: Implement** `decoders.py` spostando la logica da `crypto_decoders.py`; `DecoderChainUnit.run` ora chiama `decode_chain`.
- [ ] **Step 4: Run tests** → PASS; `pytest -q` verde (i test crypto esistenti restano verdi).
- [ ] **Step 5: Commit** — `"refactor(v2): shared decoder-chain helper"`.

---

### Task 2: Riconoscimento nuovi tipi di file

**Files:**
- Modify: `lampo/detect.py`
- Test: `tests/test_detect_filekinds.py`

**Interfaces:**
- Produces: `detect_file_kind` riconosce anche `IMAGE` (PNG/JPG/GIF/BMP dai magic), `AUDIO` (WAV/RIFF), `PCAP` (pcap/pcapng), `ELF`, `PE` (MZ), oltre a PEM/HASH/B64/ARCHIVE/UNKNOWN.

- [ ] **Step 1: Write the failing test** — file con magic PNG → "IMAGE"; `\x7fELF` → "ELF"; magic pcap → "PCAP"; byte casuali → "UNKNOWN".
- [ ] **Step 2: Run it, verify it fails** → FAIL.
- [ ] **Step 3: Implement** i controlli magic in `detect_file_kind`.
- [ ] **Step 4: Run tests** → PASS; `pytest -q` verde.
- [ ] **Step 5: Commit** — `"feat(v2): detect image/audio/pcap/ELF/PE"`.

---

### Task 3: EncodingUnit (base58/base85/morse + QR)

**Files:**
- Create: `lampo/units/encoding.py`
- Test: `tests/test_encoding.py`

**Interfaces:**
- Consumes: `decode_chain` (T1), BaseUnit, Ctx.
- Produces: `class EncodingUnit(BaseUnit)` (category "encoding", cost 1); `matches` se BLOB o FILE(UNKNOWN/B64/IMAGE); `run` prova base58/base85/ascii85/morse (pure-python, in casa) e, per immagini, `zbarimg` (QR/barcode) via runner; passa i risultati a `decode_chain` e valida i flag.

- [ ] **Step 1: Write the failing test** — un flag codificato base58 → trovato (sorgente TARGET); morse `.-..` → decodifica; QR via FakeRunner(zbarimg→fixture) → flag.
- [ ] **Step 2: Run it, verify it fails** → FAIL.
- [ ] **Step 3: Implement** `EncodingUnit` + decoder base58/base85/morse in casa.
- [ ] **Step 4: Run tests** → PASS; `pytest -q` verde.
- [ ] **Step 5: Commit** — `"feat(v2): encoding unit (base58/base85/morse/QR)"`.

---

### Task 4: StegoUnit

**Files:**
- Create: `lampo/units/stego.py`
- Test: `tests/test_stego.py`

**Interfaces:**
- Consumes: `decode_chain` (T1), ToolRunner, FlagMatcher, `validated_flags_from_output`.
- Produces: `class StegoUnit(BaseUnit)` (category "stego", cost 2); `matches` se FILE(IMAGE/AUDIO) o file-kind UNKNOWN; `run` lancia `exiftool`, `strings`, `binwalk`, `steghide extract` (passphrase vuota + `--creds`), `zsteg` (PNG/BMP); estrae LSB con Pillow; i dati estratti passano per `decode_chain`; flag con guard. Tool mancante → "non disponibile" per-tool.

- [ ] **Step 1: Write the failing test** — con FakeRunner: `strings` fixture con un flag → finding (TARGET, non da input); `steghide` mancante → finding "non disponibile"; **LSB reale**: genera un PNG con Pillow che nasconde "flag{lsb}" nei LSB → la unit lo estrae.
- [ ] **Step 2: Run it, verify it fails** → FAIL.
- [ ] **Step 3: Implement** `StegoUnit` + estrattore LSB Pillow.
- [ ] **Step 4: Run tests** → PASS; `pytest -q` verde.
- [ ] **Step 5: Commit** — `"feat(v2): stego unit (exiftool/strings/binwalk/steghide/zsteg/LSB)"`.

---

### Task 5: ForensicsUnit

**Files:**
- Create: `lampo/units/forensics.py`
- Test: `tests/test_forensics.py`

**Interfaces:**
- Consumes: ToolRunner, `decode_chain`, `validated_flags_from_output`.
- Produces: `class ForensicsUnit(BaseUnit)` (category "forensics", cost 3); `matches` se FILE(ARCHIVE/PCAP/UNKNOWN); `run` lancia `binwalk`/`foremost` (carving) e `tshark -r` per pcap; scandisce output+file carvati per flag (guard). Tool mancante → "non disponibile".

- [ ] **Step 1: Write the failing test** — FakeRunner: `tshark` fixture (pcap) con un flag → finding; `binwalk` fixture elenca un file annidato → finding; tool mancante → "non disponibile".
- [ ] **Step 2: Run it, verify it fails** → FAIL.
- [ ] **Step 3: Implement** `ForensicsUnit`.
- [ ] **Step 4: Run tests** → PASS; `pytest -q` verde.
- [ ] **Step 5: Commit** — `"feat(v2): forensics unit (binwalk/foremost/tshark)"`.

---

### Task 6: BinaryTriageUnit (assistita)

**Files:**
- Create: `lampo/units/binary.py`
- Test: `tests/test_binary.py`

**Interfaces:**
- Consumes: ToolRunner, `validated_flags_from_output`.
- Produces: `class BinaryTriageUnit(BaseUnit)` (category "binary", cost 2); `matches` se FILE(ELF/PE); `run` lancia `file`, `checksec`, `strings`, `nm`, `radare2` (`izz`,`afl`): emette findings informativi (protezioni, simboli) + eventuali flag nelle stringhe (guard). **Nessun exploit.** Tool mancante → "non disponibile".

- [ ] **Step 1: Write the failing test** — FakeRunner: `strings` fixture con un flag → finding (TARGET); `checksec` fixture → finding info; nessuna chiamata a tool di exploitation (solo i tool di triage nella lista comandi).
- [ ] **Step 2: Run it, verify it fails** → FAIL.
- [ ] **Step 3: Implement** `BinaryTriageUnit`.
- [ ] **Step 4: Run tests** → PASS; `pytest -q` verde.
- [ ] **Step 5: Commit** — `"feat(v2): binary triage unit (assisted)"`.

---

### Task 7: Integrazione (registry + report)

**Files:**
- Modify: `lampo/units/__init__.py` (`_UNIT_MODULES`), `lampo/report.py` (`KNOWN_CATEGORIES`)
- Test: `tests/test_integration_phase2.py`

**Interfaces:**
- Produces: `discover()` registra anche encoding/stego/forensics/binary; `KNOWN_CATEGORIES` include le nuove categorie (ordinate, con "non disponibile" se vuote).

- [ ] **Step 1: Write the failing test** — dopo `discover()`, il registry contiene le 4 nuove unit; un report con un finding "stego" mostra la sezione "stego"; categorie nuove assenti → "non disponibile".
- [ ] **Step 2: Run it, verify it fails** → FAIL.
- [ ] **Step 3: Implement** l'aggiunta a `_UNIT_MODULES` e `KNOWN_CATEGORIES`.
- [ ] **Step 4: Run full suite** → tutto verde. Smoke manuale: `lampo <png-con-flag-LSB>` e via GUI un file stego.
- [ ] **Step 5: Commit** — `"feat(v2): register new categories in discovery + report"`.

---

## Note di esecuzione

- Installa i tool mancanti prima dei task che li usano: `sudo apt-get install -y steghide radare2 checksec zbar-tools` e `sudo gem install zsteg`. Se un'installazione fallisce (rete/permessi), la relativa unit resta testata col percorso "non disponibile" e si annota a ledger.
- I test non lanciano i tool pesanti reali: usano `FakeRunner` + fixture. Reali e deterministici: encoding (base58/base85/morse) e l'LSB con Pillow.
- **Fase 3 (fuori da questo piano):** web-exploitation risolutiva — upload→webshell→RCE (la tecnica usata a mano sulla CTF), sqlmap/hydra al livello solve, ricorsione cross-unit profonda, auto-submit CTFd/rCTF.
