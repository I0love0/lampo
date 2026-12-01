"""Rilevazione flag con validazione per provenienza.

Regola chiave: un flag e' *validato* solo se la sua sorgente e' il bersaglio
(TARGET), mai se proviene da un nostro input (OUR_INPUT: wordlist, template
nuclei, esempi nell'output di un tool). Solo un flag validato puo' fermare la run.
"""

from __future__ import annotations

import enum
import re
from dataclasses import dataclass


class FlagSource(str, enum.Enum):
    TARGET = "TARGET"
    OUR_INPUT = "OUR_INPUT"


@dataclass
class FlagCandidate:
    value: str
    source: str
    validated: bool


class FlagMatcher:
    def __init__(self, pattern: str):
        self.pattern = re.compile(pattern)

    def scan(self, text: str, source: FlagSource | str) -> list[FlagCandidate]:
        src = source.value if isinstance(source, FlagSource) else str(source)
        validated = src == FlagSource.TARGET.value
        out: list[FlagCandidate] = []
        seen: set[str] = set()
        for m in self.pattern.finditer(text or ""):
            value = m.group(0)
            if value in seen:
                continue
            seen.add(value)
            out.append(FlagCandidate(value=value, source=src, validated=validated))
        return out


def validated_flags_from_output(matcher: FlagMatcher, text: str, our_input: str) -> list[str]:
    """Flag validate dall'output di un tool, ESCLUSE quelle echeggiate da un nostro
    input (comando/header/wordlist): una stringa tipo-flag che abbiamo mandato noi e
    che riaffiora nell'output non proviene dal bersaglio, quindi non si valida.
    """
    our = our_input or ""
    out: list[str] = []
    for cand in matcher.scan(text, FlagSource.TARGET):
        if cand.validated and cand.value not in our and cand.value not in out:
            out.append(cand.value)
    return out
