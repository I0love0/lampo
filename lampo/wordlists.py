"""Indice wordlist: scopre quelle presenti sulla macchina, niente percorsi fissi.

Mappa (scopo, scaglione) -> file candidati, relativi alle root scoperte
(di default SecLists in /usr/share/seclists e /usr/share/wordlists). Lo scaglione
small->large serve ai "quick win prima": si parte piccolo e si sale.
"""

from __future__ import annotations

from pathlib import Path

DEFAULT_ROOTS = [Path("/usr/share/seclists"), Path("/usr/share/wordlists")]

# Primo candidato esistente vince. I path sono relativi a una root.
CANDIDATES: dict[str, dict[str, list[str]]] = {
    "web_dirs": {
        "small": ["Discovery/Web-Content/common.txt", "dirb/common.txt", "common.txt"],
        "medium": [
            "Discovery/Web-Content/directory-list-2.3-medium.txt",
            "Discovery/Web-Content/raft-medium-directories.txt",
        ],
        "large": [
            "Discovery/Web-Content/directory-list-2.3-big.txt",
            "Discovery/Web-Content/raft-large-directories.txt",
        ],
    },
    "dns": {
        "small": ["Discovery/DNS/subdomains-top1million-5000.txt"],
        "medium": ["Discovery/DNS/subdomains-top1million-20000.txt"],
        "large": ["Discovery/DNS/bitquark-subdomains-top100000.txt", "Discovery/DNS/jhaddix-all.txt"],
    },
    "passwords": {
        "small": [
            "Passwords/Common-Credentials/10-million-password-list-top-1000.txt",
            "Passwords/Common-Credentials/best110.txt",
        ],
        "medium": ["Passwords/Common-Credentials/10-million-password-list-top-100000.txt"],
        "large": ["Passwords/Leaked-Databases/rockyou.txt", "rockyou.txt"],
    },
    "usernames": {
        "small": ["Usernames/top-usernames-shortlist.txt"],
        "medium": ["Usernames/Names/names.txt"],
        "large": ["Usernames/xato-net-10-million-usernames.txt"],
    },
}

_TIER_ORDER = ["small", "medium", "large"]


class WordlistIndex:
    def __init__(self, roots: list[Path | str]):
        self.roots = [Path(r) for r in roots if Path(r).is_dir()]

    @classmethod
    def discover(cls, roots: list[Path | str] | None = None) -> "WordlistIndex":
        return cls(list(roots) if roots is not None else DEFAULT_ROOTS)

    def get(self, purpose: str, tier: str = "small") -> Path | None:
        for rel in CANDIDATES.get(purpose, {}).get(tier, []):
            for root in self.roots:
                p = root / rel
                if p.is_file():
                    return p
        return None

    def best(self, purpose: str) -> Path | None:
        """Primo scaglione disponibile, dal piu' piccolo."""
        for tier in _TIER_ORDER:
            found = self.get(purpose, tier)
            if found is not None:
                return found
        return None
