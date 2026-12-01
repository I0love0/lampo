"""Indice wordlist configurabile: cartelle + ruoli nominati, scelta per-azione.

Sorgenti: dir di default (SecLists, /usr/share/wordlists) + dir da config
(`~/.config/lampo/wordlists.toml`) + `--wordlist-dir` (CLI). Ruoli nominati con
scaglione small/medium/large; override espliciti per-ruolo nel config.
"""

from __future__ import annotations

import tomllib
from pathlib import Path

DEFAULT_DIRS = [Path("/usr/share/seclists"), Path("/usr/share/wordlists")]
DEFAULT_ROOTS = DEFAULT_DIRS  # alias retro-compatibile
DEFAULT_CONFIG = Path.home() / ".config/lampo/wordlists.toml"

# ruolo -> scaglione -> candidati (relativi a una root). Primo esistente vince.
ROLES: dict[str, dict[str, list[str]]] = {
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
    "ssh_creds": {
        "small": ["Passwords/Default-Credentials/ssh-betterdefaultpasslist.txt", "Passwords/Default-Credentials/default-passwords.txt"],
        "medium": ["Passwords/Default-Credentials/ssh-betterdefaultpasslist.txt"],
        "large": ["Passwords/Common-Credentials/10-million-password-list-top-100000.txt"],
    },
    "ftp_creds": {
        "small": ["Passwords/Default-Credentials/ftp-betterdefaultpasslist.txt", "Passwords/Default-Credentials/default-passwords.txt"],
        "medium": ["Passwords/Default-Credentials/ftp-betterdefaultpasslist.txt"],
        "large": ["Passwords/Common-Credentials/10-million-password-list-top-100000.txt"],
    },
    "lfi": {
        "small": ["Fuzzing/LFI/LFI-Jhaddix.txt", "Fuzzing/LFI/LFI-gracefulsecurity-linux.txt"],
        "medium": ["Fuzzing/LFI/LFI-Jhaddix.txt"],
        "large": ["Fuzzing/LFI/LFI-Jhaddix.txt"],
    },
    "xss": {
        "small": ["Fuzzing/XSS/XSS-Jhaddix.txt", "Fuzzing/XSS/XSS-RSNAKE.txt"],
        "medium": ["Fuzzing/XSS/XSS-Jhaddix.txt"],
        "large": ["Fuzzing/XSS/XSS-Jhaddix.txt"],
    },
    "web_shells": {
        "small": ["Web-Shells/PHP/php-reverse-shell.php"],
        "medium": ["Web-Shells/PHP/php-reverse-shell.php"],
        "large": ["Web-Shells/PHP/php-reverse-shell.php"],
    },
}
CANDIDATES = ROLES  # alias retro-compatibile

_TIER_ORDER = ["small", "medium", "large"]


class WordlistIndex:
    def __init__(self, roots: list[Path | str], overrides: dict | None = None):
        self.roots = [Path(r) for r in roots if Path(r).is_dir()]
        self.overrides = {k: Path(v) for k, v in (overrides or {}).items()}

    @classmethod
    def discover(cls, roots: list[Path | str] | None = None) -> "WordlistIndex":
        return cls(list(roots) if roots is not None else DEFAULT_DIRS)

    @classmethod
    def from_config(cls, extra_dirs=None, config_path=None, extra_overrides=None) -> "WordlistIndex":
        dirs: list[Path] = list(DEFAULT_DIRS)
        overrides: dict[str, str] = {}
        path = Path(config_path) if config_path else DEFAULT_CONFIG
        if path and path.is_file():
            try:
                with open(path, "rb") as fh:
                    data = tomllib.load(fh)
            except (OSError, tomllib.TOMLDecodeError):
                data = {}
            # tollera config con tipi sbagliati (anti-obiettivo: niente crash su config errata)
            raw_dirs = data.get("dirs", [])
            if isinstance(raw_dirs, list):
                dirs.extend(Path(d) for d in raw_dirs if isinstance(d, str))
            raw_roles = data.get("roles")
            if isinstance(raw_roles, dict):
                overrides.update({k: str(v) for k, v in raw_roles.items() if isinstance(v, str)})
        if isinstance(extra_dirs, (list, tuple)):
            dirs.extend(Path(d) for d in extra_dirs if isinstance(d, str))
        # override per-run (GUI/chiamante): vincono sul toml, valori non-stringa ignorati
        if isinstance(extra_overrides, dict):
            overrides.update({k: str(v) for k, v in extra_overrides.items() if isinstance(v, str)})
        return cls(dirs, overrides)

    def get(self, role: str, tier: str = "small") -> Path | None:
        ov = self.overrides.get(role)
        if ov is not None and ov.is_file():
            return ov
        for rel in ROLES.get(role, {}).get(tier, []):
            for root in self.roots:
                p = root / rel
                if p.is_file():
                    return p
        return None

    def best(self, role: str) -> Path | None:
        for tier in _TIER_ORDER:
            found = self.get(role, tier)
            if found is not None:
                return found
        return None

    def roles(self) -> dict[str, Path]:
        """Ruoli risolti a un file (per la GUI): {ruolo: path}."""
        out: dict[str, Path] = {}
        for role in ROLES:
            found = self.best(role)
            if found is not None:
                out[role] = found
        return out
