from lampo.units import discover
from lampo.report import KNOWN_CATEGORIES, Reporter
from lampo.provenance import Store
from lampo.scheduler import RunResult


def test_discover_registers_new_units():
    reg = discover()
    names = {c.__name__ for c in reg._classes}
    assert {"EncodingUnit", "StegoUnit", "ForensicsUnit", "BinaryTriageUnit"} <= names


def test_known_categories_include_new():
    for cat in ("stego", "forensics", "encoding", "binary"):
        assert cat in KNOWN_CATEGORIES


def test_empty_new_category_shows_non_disponibile(tmp_path):
    store = Store(tmp_path)  # nessun finding
    paths = Reporter().write(store, RunResult([], None, False), tmp_path)
    md = paths["md"].read_text()
    assert "## stego" in md
    assert "non disponibile" in md.lower()
