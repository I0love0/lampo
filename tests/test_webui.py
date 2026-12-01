import asyncio
import base64

from lampo.web.runner import RunManager, RunActiveError


def _double_b64(s: str) -> str:
    return base64.b64encode(base64.b64encode(s.encode())).decode()


async def _drain(agen):
    out = []
    async for e in agen:
        out.append(e)
    return out


def test_runmanager_runs_and_streams(tmp_path):
    rm = RunManager(base_outdir=tmp_path)

    async def scenario():
        rid = await rm.start(_double_b64("flag{rm}"), {"flag_format": r"flag\{[^}]+\}"})
        evs = await _drain(rm.events(rid))
        return rid, evs

    rid, evs = asyncio.run(scenario())
    assert any(e.kind == "flag" and e.data["value"] == "flag{rm}" for e in evs)
    assert evs[-1].kind == "done"
    assert rm.result(rid).flag == "flag{rm}"


def test_runmanager_rejects_second_active_run(tmp_path):
    rm = RunManager(base_outdir=tmp_path)

    async def scenario():
        rid1 = await rm.start(_double_b64("flag{a}"), {"flag_format": r"flag\{[^}]+\}"})
        try:
            await rm.start(_double_b64("flag{b}"), {"flag_format": r"flag\{[^}]+\}"})
            result = "no-reject"
        except RunActiveError:
            result = "rejected"
        await _drain(rm.events(rid1))
        return result

    assert asyncio.run(scenario()) == "rejected"
