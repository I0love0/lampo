import base64
import json

from lampo.token import decode_token, encode_token, int_fields, set_field


def _b64u(d):
    return base64.urlsafe_b64encode(json.dumps(d).encode()).decode().rstrip("=")


def test_decode_base64_json_unsigned():
    t = decode_token("eyJJRCI6NzN9")  # base64 di {"ID":73}
    assert t is not None
    assert t.obj == {"ID": 73}
    assert t.signed is False


def test_encode_round_trip_after_set_field():
    t = decode_token("eyJJRCI6NzN9")
    enc = encode_token(set_field(t, "ID", 1))
    assert decode_token(enc).obj == {"ID": 1}


def test_int_fields_top_level_ints_only():
    # bool è sottotipo di int ma NON va trattato come campo intero iniettabile
    assert int_fields({"ID": 73, "u": "a", "ok": True}) == ["ID"]


def test_jwt_is_detected_as_signed_and_not_rewritten():
    jwt = _b64u({"alg": "HS256"}) + "." + _b64u({"ID": 1}) + ".sig"
    t = decode_token(jwt)
    assert t is not None
    assert t.signed is True
    assert t.obj == {"ID": 1}


def test_garbage_is_none():
    assert decode_token("nonsense!!") is None
