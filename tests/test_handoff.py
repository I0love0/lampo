import base64

from lampo.handoff import Handoff, cyberchef_url, handoffs
from lampo.provenance import Store, Finding


def _f(value, category):
    return Finding(value, category, "tool", "cmd", None, "r", "TARGET", 0.0)


def test_cyberchef_url_prefix_and_base64(tmp_path):
    url = cyberchef_url("ciao")
    assert url.startswith("https://gchq.github.io/CyberChef/#input=")
    encoded = url.split("#input=", 1)[1]
    assert base64.urlsafe_b64decode(encoded).decode() == "ciao"


def test_cyberchef_url_truncates_at_limit():
    url = cyberchef_url("ABCDEFGH", limit=4)
    assert url == cyberchef_url("ABCD")


def test_cyberchef_url_is_urlsafe_no_plus_or_slash():
    # "ÿÿÿ" in standard base64 contains '/'; urlsafe must emit '_' instead.
    url = cyberchef_url("ÿÿÿ")
    encoded = url.split("#input=", 1)[1]
    assert "+" not in encoded
    assert "/" not in encoded
    assert "_" in encoded  # proves the urlsafe alphabet is in use


def test_handoffs_crypto_without_flag(tmp_path):
    store = Store(tmp_path)
    store.add(_f("4a6f6b65", "crypto"))
    hs = handoffs(store)
    assert len(hs) == 1
    h = hs[0]
    assert isinstance(h, Handoff)
    assert h.category == "crypto"
    assert h.tool == "CyberChef"
    assert h.url is not None
    assert h.url.startswith("https://gchq.github.io/CyberChef/#input=")
    assert h.command is None


def test_handoffs_empty_when_flag_present(tmp_path):
    store = Store(tmp_path)
    store.add(_f("4a6f6b65", "crypto"))
    store.add(_f("flag{x}", "flag"))
    assert handoffs(store) == []


def test_handoffs_crypto_url_uses_first_finding_value(tmp_path):
    store = Store(tmp_path)
    store.add(_f("primo", "crypto"))
    store.add(_f("secondo", "crypto"))
    hs = handoffs(store)
    assert hs[0].url == cyberchef_url("primo")


def test_handoffs_command_based_categories(tmp_path):
    store = Store(tmp_path)
    store.add(_f("ELF", "binary"))
    store.add(_f("cap.pcap", "forensics"))
    store.add(_f("img.png", "stego"))
    store.add(_f("http://h/x", "web"))
    by_cat = {h.category: h for h in handoffs(store)}

    assert by_cat["binary"].tool == "Ghidra"
    assert by_cat["binary"].command == "ghidra <file>"
    assert by_cat["binary"].url is None

    assert by_cat["forensics"].tool == "Wireshark"
    assert by_cat["forensics"].command == "wireshark <file>"

    assert by_cat["stego"].tool == "stego-toolkit"
    assert by_cat["stego"].command == "zsteg -a <file>"

    assert by_cat["web"].tool == "Burp"
    assert by_cat["web"].command == "lampo <target> --proxy http://127.0.0.1:8080"


def test_handoffs_services_has_no_url_or_command(tmp_path):
    store = Store(tmp_path)
    store.add(_f("22/tcp ssh", "services"))
    hs = handoffs(store)
    assert len(hs) == 1
    assert hs[0].tool == "nmap"
    assert hs[0].url is None
    assert hs[0].command is None


def test_handoffs_encoding_uses_cyberchef(tmp_path):
    store = Store(tmp_path)
    store.add(_f("SGVsbG8=", "encoding"))
    hs = handoffs(store)
    assert hs[0].tool == "CyberChef"
    assert hs[0].url == cyberchef_url("SGVsbG8=")


def test_handoffs_dedup_and_stable_order(tmp_path):
    store = Store(tmp_path)
    store.add(_f("a", "services"))
    store.add(_f("b", "crypto"))
    store.add(_f("c", "services"))
    store.add(_f("d", "binary"))
    cats = [h.category for h in handoffs(store)]
    assert cats == ["services", "crypto", "binary"]


def test_handoffs_skips_categories_not_in_map(tmp_path):
    store = Store(tmp_path)
    store.add(_f("something", "misc"))
    assert handoffs(store) == []
