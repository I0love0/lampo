"""Helper condivisi per i test delle unit: un runner finto deterministico."""

from lampo.runner import ToolResult


class FakeRunner:
    """Finge l'esecuzione dei tool: ritorna output registrato per nome binario."""

    def __init__(self, outputs: dict[str, str] | None = None, missing: bool = False):
        self.outputs = outputs or {}
        self.missing = missing
        self.calls: list[list[str]] = []

    async def run(self, cmd, timeout):
        self.calls.append(list(cmd))
        if self.missing:
            return ToolResult(cmd, 127, "", "comando non trovato", 0.0, missing=True)
        out = self.outputs.get(cmd[0], "")
        return ToolResult(cmd, 0, out, "", 0.1)

    def last_cmd_str(self) -> str:
        return " ".join(self.calls[-1]) if self.calls else ""

    def all_cmds_str(self) -> str:
        return "\n".join(" ".join(c) for c in self.calls)
