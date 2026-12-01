"""Auto-submit del flag a CTFd/rCTF. Opt-in: parte solo con config esplicita.

Il token arriva dall'utente (config) e NON compare mai nel SubmitResult. Il
trasporto HTTP e' iniettabile (`http`) per i test; di default usa urllib (stdlib).
"""

from __future__ import annotations

import json as _json
import urllib.request
from dataclasses import dataclass


@dataclass
class SubmitResult:
    status: str  # correct | incorrect | already_solved | error | disabled
    detail: str = ""


def _default_http(method: str, url: str, headers: dict, json_body: dict) -> dict:
    data = _json.dumps(json_body).encode()
    req = urllib.request.Request(
        url, data=data, method=method,
        headers={**headers, "Content-Type": "application/json"},
    )
    with urllib.request.urlopen(req, timeout=30) as resp:  # noqa: S310 (URL dall'utente)
        return _json.loads(resp.read().decode() or "{}")


def submit_flag(config, flag: str, http=None) -> SubmitResult:
    if not getattr(config, "platform", None) or not getattr(config, "submit_url", None):
        return SubmitResult("disabled", "auto-submit non configurato")
    http = http or _default_http
    base = config.submit_url.rstrip("/")
    try:
        if config.platform == "ctfd":
            cid = config.challenge_id
            try:  # CTFd si aspetta un intero
                cid = int(cid)
            except (TypeError, ValueError):
                pass
            resp = http(
                "POST", f"{base}/api/v1/challenges/attempt",
                {"Authorization": f"Token {config.submit_token}"},
                {"challenge_id": cid, "submission": flag},
            )
            data = resp.get("data") or {}
            return SubmitResult(data.get("status", "error"), str(data.get("message", "")))
        if config.platform == "rctf":
            resp = http(
                "POST", f"{base}/api/v1/challs/{config.challenge_id}/submit",
                {"Authorization": f"Bearer {config.submit_token}"},
                {"flag": flag},
            )
            kind = resp.get("kind", "error")
            status = {
                "goodFlag": "correct",
                "badFlag": "incorrect",
                "badAlreadySolved": "already_solved",
                "alreadySolvedChallenge": "already_solved",
            }.get(kind, "error")
            return SubmitResult(status, str(resp.get("message", "")))
        return SubmitResult("error", f"piattaforma sconosciuta: {config.platform}")
    except Exception as exc:  # rete/parse: non far crashare la run
        return SubmitResult("error", str(exc))
