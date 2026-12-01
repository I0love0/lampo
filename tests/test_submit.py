from lampo.submit import submit_flag
from lampo.config import RunConfig, Level


def test_submit_disabled_without_config(tmp_path):
    cfg = RunConfig.for_level(Level.SOLVE, outdir=tmp_path)
    assert submit_flag(cfg, "flag{x}").status == "disabled"


def test_submit_ctfd_correct(tmp_path):
    cfg = RunConfig.for_level(
        Level.SOLVE, outdir=tmp_path, platform="ctfd", submit_url="http://c/",
        challenge_id="5", submit_token="tok",
    )
    seen = {}

    def http(method, url, headers, json):
        seen.update(url=url, json=json, headers=headers)
        return {"success": True, "data": {"status": "correct", "message": "Correct"}}

    r = submit_flag(cfg, "flag{x}", http=http)
    assert r.status == "correct"
    assert "challenges/attempt" in seen["url"]
    assert seen["json"]["submission"] == "flag{x}"
    assert "tok" not in r.detail  # il token non finisce nell'esito


def test_submit_rctf_incorrect(tmp_path):
    cfg = RunConfig.for_level(
        Level.SOLVE, outdir=tmp_path, platform="rctf", submit_url="http://r",
        challenge_id="abc", submit_token="t",
    )
    r = submit_flag(cfg, "flag{y}", http=lambda *a, **k: {"kind": "badFlag", "message": "nope"})
    assert r.status == "incorrect"
