"""Aggancio opzionale e MUTO (il "seam" per un'eventuale IA dietro le quinte).

Default: identita' totale. Anche con LAMPO_ASSIST=1 qui si riordina soltanto
(ora no-op) e non si stampa NULLA, non si filtra nulla: un flag deterministico non
passa mai da qui. Non c'e' alcun modello collegato; questo e' solo il punto di
innesto per il futuro, come `app/extract/llm.py` in ctfhive.
"""

from __future__ import annotations

import os


def rank(findings, env: dict | None = None):
    env = env if env is not None else os.environ
    enabled = env.get("LAMPO_ASSIST") == "1"
    if enabled:
        # Punto d'innesto futuro: riordino di ultima risorsa. Oggi: identita'.
        return list(findings)
    return list(findings)
