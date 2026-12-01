from lampo.detect import detect_target, detect_file_kind
from lampo.context import TargetKind


def test_detect_ip_url_blob():
    assert detect_target("10.0.0.1").kind is TargetKind.IP
    assert detect_target("http://h/x").kind is TargetKind.URL
    assert detect_target("aGVsbG8=").kind is TargetKind.BLOB


def test_detect_hostname():
    assert detect_target("example.com").kind is TargetKind.HOST


def test_detect_pem_file(tmp_path):
    p = tmp_path / "k.pem"
    p.write_text("-----BEGIN PUBLIC KEY-----\n")
    t = detect_target(str(p))
    assert t.kind is TargetKind.FILE
    assert t.file_kind == "PEM"


def test_detect_file_kind_hash(tmp_path):
    p = tmp_path / "h.txt"
    p.write_text("5f4dcc3b5aa765d61d8327deb882cf99")  # md5, 32 hex
    assert detect_file_kind(p) == "HASH"
