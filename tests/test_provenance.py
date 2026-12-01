from lampo.provenance import Finding, Store


def test_add_and_retrieve_finding(tmp_path):
    s = Store(tmp_path)
    ref = s.save_output("nmap.txt", b"80/tcp open")
    s.add(
        Finding("80/http", "services", "nmap", "nmap -F t", ref, "porta aperta", "TARGET", 0.0)
    )
    got = s.by_category("services")
    assert got[0].command == "nmap -F t"
    assert (tmp_path / ref).exists()
    assert (tmp_path / ref).read_bytes() == b"80/tcp open"
