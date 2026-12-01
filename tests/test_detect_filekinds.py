from lampo.detect import detect_file_kind


def _w(tmp_path, name, data):
    p = tmp_path / name
    p.write_bytes(data)
    return p


def test_png_image(tmp_path):
    assert detect_file_kind(_w(tmp_path, "a.png", b"\x89PNG\r\n\x1a\n" + b"\x00" * 20)) == "IMAGE"


def test_jpg_image(tmp_path):
    assert detect_file_kind(_w(tmp_path, "a.jpg", b"\xff\xd8\xff\xe0" + b"\x00" * 20)) == "IMAGE"


def test_wav_audio(tmp_path):
    assert detect_file_kind(_w(tmp_path, "a.wav", b"RIFF\x00\x00\x00\x00WAVE" + b"\x00" * 8)) == "AUDIO"


def test_elf(tmp_path):
    assert detect_file_kind(_w(tmp_path, "a.bin", b"\x7fELF" + b"\x00" * 20)) == "ELF"


def test_pe(tmp_path):
    assert detect_file_kind(_w(tmp_path, "a.exe", b"MZ" + b"\x00" * 20)) == "PE"


def test_pcap(tmp_path):
    assert detect_file_kind(_w(tmp_path, "a.pcap", b"\xd4\xc3\xb2\xa1" + b"\x00" * 20)) == "PCAP"


def test_unknown(tmp_path):
    assert detect_file_kind(_w(tmp_path, "a.bin", b"\x01\x02randomxyz\x99")) == "UNKNOWN"
