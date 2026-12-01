from lampo.report import Reporter
from lampo.provenance import Store, Finding
from lampo.scheduler import RunResult


def test_report_has_provenance_and_handles_no_flag(tmp_path):
    store = Store(tmp_path)
    store.add(
        Finding(
            "/admin", "web", "feroxbuster", "feroxbuster -u http://h", "loot/ferox.txt",
            "percorso (200)", "TARGET", 0.0,
        )
    )
    paths = Reporter().write(store, RunResult(store.all(), None, False), tmp_path)
    md = paths["md"].read_text()
    assert "comando" in md.lower()
    assert "non disponibile" in md.lower()  # flag assente + categorie vuote
    assert "/admin" in md
    assert paths["json"].exists()


def test_report_shows_flag(tmp_path):
    store = Store(tmp_path)
    store.add(Finding("flag{x}", "flag", "decoder-chain", "chain", None, "trovato", "TARGET", 0.0))
    paths = Reporter().write(store, RunResult(store.all(), "flag{x}", True), tmp_path)
    assert "flag{x}" in paths["md"].read_text()


def test_report_has_handoff_section_when_unsolved(tmp_path):
    store = Store(tmp_path)
    store.add(
        Finding("4a6f6b65", "crypto", "xor", "xor-bruteforce", None, "candidato", "TARGET", 0.0)
    )
    paths = Reporter().write(store, RunResult(store.all(), None, False), tmp_path)
    md = paths["md"].read_text()
    assert "Prossimi passi manuali" in md
    assert "CyberChef" in md
    # il materiale precaricato (URL) compare nel report
    assert "https://gchq.github.io/CyberChef/#input=" in md


def test_report_omits_handoff_section_when_flag_present(tmp_path):
    store = Store(tmp_path)
    store.add(Finding("4a6f6b65", "crypto", "xor", "xor-bruteforce", None, "candidato", "TARGET", 0.0))
    store.add(Finding("flag{x}", "flag", "decoder-chain", "chain", None, "trovato", "TARGET", 0.0))
    paths = Reporter().write(store, RunResult(store.all(), "flag{x}", True), tmp_path)
    md = paths["md"].read_text()
    assert "Prossimi passi manuali" not in md
