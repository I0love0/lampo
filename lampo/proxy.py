"""Proxy upstream opzionale (es. Burp Suite): helper puri + reachability.

L'idea: instradare i tool HTTP di lampo attraverso un proxy a monte, cosi' dopo
una run la Proxy History / Sitemap di Burp risultano gia' popolate. Tutto e'
opt-in: con `proxy` falsy ogni helper non aggiunge nulla e i comandi restano
identici a prima.
"""

from __future__ import annotations

import asyncio
from urllib.parse import urlparse


def canonical(value: str) -> str:
    """Normalizza un proxy in "scheme://host:port".

    Aggiunge "http://" se manca lo schema e ":8080" se manca la porta.
    Idempotente. Es.: "127.0.0.1" -> "http://127.0.0.1:8080";
    "localhost:8080" -> "http://localhost:8080"; "http://10.0.0.1:9000" invariato.
    """
    v = (value or "").strip()
    if "://" not in v:
        v = "http://" + v
    parsed = urlparse(v)
    scheme = parsed.scheme or "http"
    host = parsed.hostname or ""
    port = parsed.port if parsed.port is not None else 8080
    return f"{scheme}://{host}:{port}"


# Mappa tool -> argomenti da appendere quando il proxy e' attivo. Alcuni tool
# verificano il certificato TLS: per questi aggiungiamo anche il flag "insecure"
# (il proxy fa da MITM con una CA non fidata). nuclei/sqlmap/whatweb non lo
# impongono, quindi ricevono solo l'argomento proxy.
def proxy_args(tool: str, proxy: str | None) -> list[str]:
    """Argomenti CLI per instradare `tool` via `proxy`.

    Con `proxy` falsy ritorna [] per qualunque tool (opt-in totale). Tool non
    noto -> []. Per whatweb lo schema viene rimosso ("host:port").
    """
    if not proxy:
        return []
    if tool == "curl":
        return ["-x", proxy, "-k"]
    if tool == "feroxbuster":
        return ["--proxy", proxy, "--insecure"]
    if tool == "nuclei":
        return ["-proxy", proxy]
    if tool == "sqlmap":
        return ["--proxy", proxy]
    if tool == "whatweb":
        hostport = proxy.split("://", 1)[-1]
        return ["--proxy", hostport]
    return []


async def proxy_reachable(proxy: str, timeout: float = 1.0) -> bool:
    """True se e' possibile aprire una connessione TCP al proxy entro `timeout`.

    Serve come guard "soft": se il proxy e' impostato ma Burp non e' in ascolto,
    il motore lo segnala (senza bloccare la run).
    """
    parsed = urlparse(canonical(proxy))
    host, port = parsed.hostname, parsed.port
    try:
        _, writer = await asyncio.wait_for(
            asyncio.open_connection(host, port), timeout
        )
    except (OSError, asyncio.TimeoutError):
        return False
    writer.close()
    try:
        await writer.wait_closed()
    except OSError:
        pass
    return True
