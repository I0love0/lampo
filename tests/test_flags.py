from lampo.flags import FlagMatcher, FlagSource

M = FlagMatcher(r"flag\{[^}]+\}")


def test_flag_from_target_is_validated():
    c = M.scan("ok flag{abc} bye", FlagSource.TARGET)
    assert c[0].value == "flag{abc}"
    assert c[0].validated is True


def test_same_flag_from_our_input_not_validated():
    c = M.scan("payload flag{abc}", FlagSource.OUR_INPUT)
    assert c[0].validated is False


def test_no_match_returns_empty():
    assert M.scan("nothing here", FlagSource.TARGET) == []


def test_validated_flags_excludes_echoed_input():
    from lampo.flags import validated_flags_from_output

    m = FlagMatcher(r"flag\{[^}]+\}")
    got = validated_flags_from_output(m, "got flag{inj} and flag{real}", "hdr flag{inj}")
    assert got == ["flag{real}"]
