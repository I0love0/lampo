import asyncio
import subprocess
import time

from lampo.runner import ToolRunner


def test_runner_emits_tool_events():
    events = []
    asyncio.run(ToolRunner(emit=events.append).run(["echo", "x"], timeout=5))
    assert any(e.kind == "tool_start" and e.data["tool"] == "echo" for e in events)
    assert any(e.kind == "tool_done" for e in events)


def test_cancel_kills_subprocess():
    async def scenario():
        rn = ToolRunner()
        t = asyncio.create_task(rn.run(["sleep", "47"], timeout=30))
        await asyncio.sleep(0.2)
        t.cancel()
        try:
            await t
        except asyncio.CancelledError:
            pass

    asyncio.run(scenario())
    time.sleep(0.1)
    leftover = subprocess.run(
        ["pgrep", "-f", "sleep 47"], capture_output=True, text=True
    ).stdout.strip()
    assert leftover == ""
