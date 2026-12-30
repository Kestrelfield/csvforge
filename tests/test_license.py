"""License key generation / verification (csvforge Pro gating)."""

import pytest

from csvforge import license as lic


def test_generate_verify_roundtrip():
    key = lic.generate_key("buyer@example.com", license_id="abc123",
                           issued="2026-12-29")
    info = lic.verify_key(key)
    assert info is not None
    assert info.email == "buyer@example.com"
    assert info.license_id == "abc123"
    assert info.issued == "2026-12-29"
    assert key.startswith("CFPRO-")


def test_generated_keys_are_unique():
    a = lic.generate_key("a@example.com")
    b = lic.generate_key("a@example.com")
    assert a != b  # random license id


def test_tampered_payload_fails():
    key = lic.generate_key("buyer@example.com")
    prefix, payload, sig = key.split("-")
    flipped = ("A" if payload[0] != "A" else "B") + payload[1:]
    assert lic.verify_key(f"{prefix}-{flipped}-{sig}") is None


def test_tampered_signature_fails():
    key = lic.generate_key("buyer@example.com")
    prefix, payload, sig = key.split("-")
    bad_sig = ("A" if sig[0] != "A" else "B") + sig[1:]
    assert lic.verify_key(f"{prefix}-{payload}-{bad_sig}") is None


def test_wrong_secret_fails():
    key = lic.generate_key("buyer@example.com", secret=b"other-secret")
    assert lic.verify_key(key) is None


@pytest.mark.parametrize("bad", [None, "", "CFPRO", "CFPRO-x", "hello",
                                 "CFPRO-@@-@@", "CFPRO-AAAA-BBBB"])
def test_garbage_keys_fail(bad):
    assert lic.verify_key(bad) is None


def test_find_license_from_env(pro_license):
    info = lic.find_license()
    assert info is not None
    assert info.email == "buyer@example.com"


def test_find_license_none_without_key(no_license):
    assert lic.find_license() is None


def test_activate_writes_file(no_license, tmp_path):
    target = tmp_path / "home" / ".csvforge" / "license.key"
    import csvforge.license as lic_mod
    original = lic_mod.license_file_path
    lic_mod.license_file_path = lambda: target
    try:
        key = lic.generate_key("buyer@example.com")
        info = lic.activate(key)
        assert info.email == "buyer@example.com"
        assert target.is_file()
        assert lic.find_license() is not None
    finally:
        lic_mod.license_file_path = original


def test_activate_rejects_invalid(no_license):
    with pytest.raises(ValueError):
        lic.activate("CFPRO-AAAA-BBBB")


def test_require_pro_raises_without_license(no_license):
    with pytest.raises(lic.ProRequiredError):
        lic.require_pro("anything")


def test_require_pro_returns_info_with_license(pro_license):
    info = lic.require_pro("anything")
    assert info.license_id == "test0001"
