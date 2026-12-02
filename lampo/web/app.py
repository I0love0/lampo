"""App FastAPI: serve la pagina e gli endpoint; esegue via RunManager (loopback)."""

from __future__ import annotations

import json
import os
import re
from pathlib import Path

from fastapi import FastAPI, HTTPException, UploadFile
from fastapi.responses import FileResponse, HTMLResponse, PlainTextResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles

from lampo.units import discover, registry
from lampo.web.runner import RunActiveError, RunManager

_MAX_UPLOAD = 50 * 1024 * 1024
_RUN_OPT_KEYS = ("level", "flag_format", "cookie", "header", "creds", "port", "path", "url", "max_time", "units",
                 "tier", "wordlists", "wordlist_dirs", "proxy")

_UNIT_INFO = {
    "DecoderChainUnit": ("Decoder a catena", "Sbuccia base64/base32/hex/rot… fino al flag"),
    "EncodingUnit": ("Encoding / QR", "base58, base85, morse, QR (zbarimg)"),
    "ServiceScanUnit": ("Scansione servizi", "nmap a due fasi: porte e servizi"),
    "WebProbeUnit": ("Enumerazione web", "whatweb, content discovery, nuclei"),
    "WebExploitUnit": ("Exploit web", "sqlmap, hydra, upload→webshell (da solve)"),
    "CookieAttackUnit": ("Attacco cookie", "Token di sessione non firmato: impersonazione (ID) e SQLi nel cookie."),
    "StegoUnit": ("Steganografia", "exiftool/strings/binwalk/steghide/zsteg/LSB"),
    "ForensicsUnit": ("Forensics", "binwalk/foremost carving, tshark (pcap)"),
    "BinaryTriageUnit": ("Binary triage", "file/checksec/strings/nm/radare2 (assistito)"),
}


def sanitize_upload_name(name: str) -> str:
    base = os.path.basename(name or "")
    base = base.replace("\x00", "")
    base = re.sub(r"[^A-Za-z0-9._-]", "_", base)
    base = base.lstrip("-.")
    return base or "upload.bin"


def create_app(run_manager: RunManager | None = None, base_outdir=None) -> FastAPI:
    if run_manager is not None:
        rm = run_manager
        base = rm.base_outdir
    else:
        base = Path(base_outdir) if base_outdir else Path("reports/web")
        rm = RunManager(base_outdir=base)
    base.mkdir(parents=True, exist_ok=True)

    app = FastAPI(title="lampo")
    static_dir = Path(__file__).parent / "static"
    static_dir.mkdir(exist_ok=True)
    app.mount("/static", StaticFiles(directory=str(static_dir)), name="static")

    @app.get("/", response_class=HTMLResponse)
    def index():
        idx = static_dir / "index.html"
        if idx.exists():
            return FileResponse(str(idx))
        return HTMLResponse("<!doctype html><meta charset=utf-8><title>lampo</title><p>UI.</p>")

    discover()

    @app.get("/api/units")
    def api_units():
        out = []
        for cls in registry.classes():
            label, desc = _UNIT_INFO.get(cls.__name__, (cls.__name__, ""))
            out.append({
                "name": cls.__name__, "category": cls.category,
                "label": label, "description": desc, "cost": cls.cost,
            })
        out.sort(key=lambda u: (u["category"], u["name"]))
        return out

    @app.get("/api/wordlists")
    def api_wordlists():
        from lampo.wordlists import ROLES, WordlistIndex
        idx = WordlistIndex.from_config()
        out = []
        for role in ROLES:
            best = idx.best(role)
            tiers = [t for t in ("small", "medium", "large") if idx.get(role, t) is not None]
            out.append({"role": role, "file": str(best) if best else None, "tiers": tiers})
        return out

    @app.post("/api/run")
    async def api_run(payload: dict):
        target = (payload or {}).get("target")
        if not target:
            raise HTTPException(400, "target mancante")
        opts = {k: payload[k] for k in _RUN_OPT_KEYS if payload.get(k) is not None}
        try:
            run_id = await rm.start(target, opts)
        except RunActiveError as exc:
            raise HTTPException(409, str(exc))
        except ValueError as exc:
            raise HTTPException(400, str(exc))
        return {"run_id": run_id}

    @app.post("/api/upload")
    async def api_upload(file: UploadFile):
        data = await file.read()
        if len(data) > _MAX_UPLOAD:
            raise HTTPException(413, "file troppo grande")
        up = base / "uploads"
        up.mkdir(parents=True, exist_ok=True)
        dest = up / sanitize_upload_name(file.filename or "upload.bin")
        dest.write_bytes(data)
        return {"path": str(dest)}

    @app.get("/api/events/{run_id}")
    async def api_events(run_id: str):
        if run_id not in rm.runs:
            raise HTTPException(404, "run inesistente")

        async def gen():
            async for ev in rm.events(run_id):
                payload = json.dumps({"kind": ev.kind, "data": ev.data}, ensure_ascii=False)
                yield f"data: {payload}\n\n"

        return StreamingResponse(gen(), media_type="text/event-stream")

    @app.get("/api/report/{run_id}")
    def api_report(run_id: str, fmt: str = "md"):
        st = rm.runs.get(run_id)
        if st is None or st.outdir is None:
            raise HTTPException(404, "run inesistente")
        name = "report.json" if fmt == "json" else "report.md"
        path = st.outdir / name
        if not path.exists():
            raise HTTPException(409, "report non ancora pronto")
        return PlainTextResponse(path.read_text(encoding="utf-8"))

    @app.post("/api/cancel/{run_id}")
    async def api_cancel(run_id: str):
        return {"cancelled": await rm.cancel(run_id)}

    return app
