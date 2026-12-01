import asyncio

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
