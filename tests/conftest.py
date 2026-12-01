"""Helper condivisi per i test delle unit: un runner finto deterministico."""

from lampo.runner import ToolResult


class FakeRunner:
    """Finge l'esecuzione dei tool: ritorna output registrato per nome binario."""

    def __init__(self, outputs: dict[str, str] | None = None, missing: bool = False,
                 match: dict[str, str] | None = None):
        self.outputs = outputs or {}
        self.match = match or {}  # substringa nel comando -> output (controllata prima di cmd[0])
        self.missing = missing
        self.calls: list[list[str]] = []

    async def run(self, cmd, timeout):
        self.calls.append(list(cmd))
        if self.missing:
            return ToolResult(cmd, 127, "", "comando non trovato", 0.0, missing=True)
        joined = " ".join(str(c) for c in cmd)
        for sub, out in self.match.items():
            if sub in joined:
                return ToolResult(cmd, 0, out, "", 0.1)
        return ToolResult(cmd, 0, self.outputs.get(cmd[0], ""), "", 0.1)

    def last_cmd_str(self) -> str:
        return " ".join(self.calls[-1]) if self.calls else ""

    def all_cmds_str(self) -> str:
        return "\n".join(" ".join(c) for c in self.calls)
