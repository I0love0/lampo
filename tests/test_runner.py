import asyncio
import time

from lampo.runner import ToolRunner


def test_run_captures_stdout():
    r = asyncio.run(ToolRunner().run(["echo", "hi"], timeout=5))
    assert r.returncode == 0
    assert "hi" in r.stdout


def test_timeout_kills():
    r = asyncio.run(ToolRunner().run(["sleep", "5"], timeout=0.3))
    assert r.timed_out is True


def test_missing_binary_is_not_crash():
    r = asyncio.run(ToolRunner().run(["definitely_not_a_tool_xyz"], timeout=5))
    assert r.missing is True
    assert r.returncode != 0


def test_cache_hits_second_call():
    rn = ToolRunner(cache={})
    a = asyncio.run(rn.run(["echo", "x"], timeout=5))
    b = asyncio.run(rn.run(["echo", "x"], timeout=5))
    assert b is a


def test_timeout_kills_whole_process_group(tmp_path):
    """Un tool (es. hydra) che genera processi figli: alla scadenza vanno uccisi
    TUTTI. Altrimenti i figli sopravvivono, tengono aperte le pipe e il drain
    post-kill resta appeso per sempre (la run di 24h del test reale)."""
    marker = tmp_path / "child_survived"
    # Il processo esterno resta vivo oltre il timeout e intanto lancia un figlio
    # che creerebbe il marker dopo 1s SOLO se sopravvive all'uccisione.
    cmd = ["sh", "-c", f"(sleep 1; touch {marker}) & sleep 10"]

    async def go():
        # Se la run resta appesa (pipe tenute dal figlio orfano), questo wait_for
        # scatta e il test fallisce: è il bug.
        return await asyncio.wait_for(ToolRunner().run(cmd, timeout=0.3), timeout=6)

    res = asyncio.run(go())
    assert res.timed_out is True
    # Oltre il ritardo del figlio: se il gruppo è stato ucciso, il marker non c'è.
    time.sleep(2)
    assert not marker.exists(), "un sottoprocesso figlio è sopravvissuto al kill"
