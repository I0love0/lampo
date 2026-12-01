"""Handoff: per ogni categoria toccata ma non risolta, suggerisce il tool
specialista giusto, con materiale precaricato dove possibile.

Deterministico, NESSUNA AI, nessun avvio automatico di app: solo suggerimenti
resi nel report. Tutto deriva dallo Store (il Reporter non riceve il target).
"""

from __future__ import annotations

import base64
from dataclasses import dataclass


@dataclass
class Handoff:
    category: str
    tool: str
    hint: str
    url: str | None = None
    command: str | None = None


def cyberchef_url(data: str, limit: int = 4096) -> str:
    """URL di CyberChef con l'input precaricato (base64 urlsafe, troncato)."""
    encoded = base64.urlsafe_b64encode(data[:limit].encode()).decode()
    return "https://gchq.github.io/CyberChef/#input=" + encoded


def handoffs(store) -> list[Handoff]:
    """Un Handoff per categoria presente (dedup, ordine stabile).

    Se c'e' un finding di categoria "flag" la sfida e' risolta -> nessun handoff.
    Le categorie non mappate vengono ignorate.
    """
    findings = store.all()
    if any(f.category == "flag" for f in findings):
        return []

    # Prima occorrenza di ogni finding per categoria, in ordine stabile.
    first: dict[str, object] = {}
    order: list[str] = []
    for f in findings:
        if f.category not in first:
            first[f.category] = f
            order.append(f.category)

    out: list[Handoff] = []
    for cat in order:
        value = first[cat].value
        if cat in ("crypto", "encoding"):
            out.append(
                Handoff(cat, "CyberChef", "Apri l'input in CyberChef", url=cyberchef_url(value))
            )
        elif cat == "binary":
            out.append(
                Handoff(
                    cat,
                    "Ghidra",
                    "Apri il binario in Ghidra (in alternativa: r2 -A)",
                    command="ghidra <file>",
                )
            )
        elif cat == "forensics":
            out.append(
                Handoff(
                    cat,
                    "Wireshark",
                    "Apri in Wireshark o estrai con binwalk -e",
                    command="wireshark <file>",
                )
            )
        elif cat == "stego":
            out.append(
                Handoff(
                    cat,
                    "stego-toolkit",
                    "Analizza con zsteg/stegsolve",
                    command="zsteg -a <file>",
                )
            )
        elif cat == "web":
            out.append(
                Handoff(
                    cat,
                    "Burp",
                    "Rifai la run con --proxy per popolare Burp",
                    command="lampo <target> --proxy http://127.0.0.1:8080",
                )
            )
        elif cat == "services":
            out.append(Handoff(cat, "nmap", "Approfondisci a mano i servizi aperti"))
        # categorie non in mappa: ignorate

    return out
