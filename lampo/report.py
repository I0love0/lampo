"""Report: terminale conciso + report.md/json con provenienza completa.

Una categoria senza finding resta "non disponibile": non si inventa nulla.
Nessuna dipendenza rigida da `rich` (fallback a stampa semplice).
"""

from __future__ import annotations

import json
from pathlib import Path

from lampo.handoff import handoffs

KNOWN_CATEGORIES = ["flag", "services", "web", "crypto", "encoding", "stego", "forensics", "binary"]


class Reporter:
    def write(self, store, result, outdir: Path | str) -> dict[str, Path]:
        outdir = Path(outdir)
        outdir.mkdir(parents=True, exist_ok=True)
        findings = store.all()

        md_path = outdir / "report.md"
        md_path.write_text(self._markdown(store, findings, result), encoding="utf-8")

        json_path = outdir / "report.json"
        json_path.write_text(
            json.dumps(
                {
                    "flag": result.flag,
                    "stopped_early": result.stopped_early,
                    "findings": [f.__dict__ for f in findings],
                },
                indent=2,
                ensure_ascii=False,
            ),
            encoding="utf-8",
        )
        return {"md": md_path, "json": json_path}

    def _markdown(self, store, findings, result) -> str:
        lines = ["# Report lampo", ""]
        lines.append(f"**Flag:** {result.flag if result.flag else 'non disponibile'}")
        lines.append("")

        by: dict[str, list] = {}
        for f in findings:
            by.setdefault(f.category, []).append(f)

        for cat in KNOWN_CATEGORIES:
            lines.append(f"## {cat}")
            items = by.get(cat, [])
            if not items:
                lines.append("non disponibile")
                lines.append("")
                continue
            for f in items:
                lines.append(f"- **{f.value}** — {f.rationale}")
                lines.append(f"  - comando: `{f.command}`")
                extra = f" · output: `{f.output_ref}`" if f.output_ref else ""
                lines.append(f"  - sorgente: {f.source}{extra}")
            lines.append("")

        for cat, items in by.items():
            if cat in KNOWN_CATEGORIES:
                continue
            lines.append(f"## {cat}")
            for f in items:
                lines.append(f"- **{f.value}** — {f.rationale} (comando: `{f.command}`)")
            lines.append("")

        hs = handoffs(store)
        if hs:
            lines.append("## Prossimi passi manuali")
            for h in hs:
                line = f"- **{h.tool}** ({h.category}): {h.hint}"
                if h.url:
                    line += f" `{h.url}`"
                elif h.command:
                    line += f" `{h.command}`"
                lines.append(line)
            lines.append("")

        return "\n".join(lines)

    def render_live(self, finding) -> None:
        print(f"[{finding.category}] {finding.value} — {finding.rationale}")

    def render_event(self, event) -> None:
        """Stampa una riga concisa per un Event del motore/runner (output live)."""
        k, d = event.kind, event.data
        if k == "unit_start":
            print(f"  > {d.get('category')} ...")
        elif k == "tool_start":
            print(f"    $ {' '.join(d.get('cmd', []))}")
        elif k == "finding":
            print(f"  [{d.get('category')}] {d.get('value')}")
        elif k == "flag":
            print(f"  == FLAG: {d.get('value')}")
