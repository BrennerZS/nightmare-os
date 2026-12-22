from __future__ import annotations

import pytest

from nightmare_identity import totp

SEED = {
    "sha1": b"12345678901234567890",
    "sha256": b"12345678901234567890123456789012",
    "sha512": b"1234567890123456789012345678901234567890123456789012345678901234",
}
# RFC 6238 Appendix B (8 digits), values read from the RFC text.
RFC6238 = [
    (59, "94287082", "46119246", "90693936"),
    (1111111109, "07081804", "68084774", "25091201"),
    (1111111111, "14050471", "67062674", "99943326"),
    (1234567890, "89005924", "91819424", "93441116"),
    (2000000000, "69279037", "90698825", "38618901"),
    (20000000000, "65353130", "77737706", "47863826"),
]
RFC4226 = ["755224", "287082", "359152", "969429", "338314", "254676", "287922", "162583", "399871", "520489"]


@pytest.mark.parametrize(("t", "sha1", "sha256", "sha512"), RFC6238)
def test_rfc6238_vectors(t, sha1, sha256, sha512):
    assert totp.totp(SEED["sha1"], t, digits=8, algo="sha1") == sha1
    assert totp.totp(SEED["sha256"], t, digits=8, algo="sha256") == sha256
    assert totp.totp(SEED["sha512"], t, digits=8, algo="sha512") == sha512


def test_rfc4226_hotp_vectors():
    assert [totp.hotp(SEED["sha1"], i) for i in range(10)] == RFC4226


def test_negative_counter_rejected():
    with pytest.raises(ValueError):
        totp.hotp(b"x", -1)


def test_agrees_with_pyotp_for_random_secrets():
    pyotp = pytest.importorskip("pyotp")
    for _ in range(25):
        secret = totp.new_secret()
        b32 = totp.b32encode(secret)
        for now in (0, 59, 1_700_000_000, 1_800_000_123):
            assert totp.totp(secret, now) == pyotp.TOTP(b32).at(now)


def test_base32_roundtrip_and_leniency():
    secret = totp.new_secret()
    text = totp.b32encode(secret)
    assert "=" not in text and text == text.upper()
    spaced = " ".join(text[i : i + 4] for i in range(0, len(text), 4)).lower()
    assert totp.b32decode(spaced) == secret


def test_otpauth_uri_is_quoted():
    uri = totp.otpauth_uri("JBSWY3DPEHPK3PXP", "ana maria@host", "Nightmare OS")
    assert uri.startswith("otpauth://totp/Nightmare%20OS%3Aana%20maria%40host?secret=JBSWY3DPEHPK3PXP")
    assert "issuer=Nightmare%20OS" in uri and "period=30" in uri


def test_scratch_codes_are_unique_eight_digits():
    codes = totp.generate_scratch_codes(10)
    assert len(set(codes)) == 10 and all(len(c) == 8 and c.isdigit() for c in codes)


NOW = 1_800_000_000


def make_file():
    f = totp.GoogleAuthFile.create(scratch=3)
    return f, f.secret


def test_verify_accepts_window_and_rejects_outside():
    f, secret = make_file()
    assert f.verify(totp.totp(secret, NOW), NOW) == "totp"
    g, secret = make_file()
    assert g.verify(totp.totp(secret, NOW - 30), NOW) == "totp"  # previous step
    assert g.verify(totp.totp(secret, NOW + 30), NOW) == "totp"  # next step
    h, secret = make_file()
    assert h.verify(totp.totp(secret, NOW - 90), NOW) is None
    assert h.verify(totp.totp(secret, NOW + 90), NOW) is None


def test_replay_of_the_same_code_is_refused():
    f, secret = make_file()
    code = totp.totp(secret, NOW)
    assert f.verify(code, NOW) == "totp"
    assert f.verify(code, NOW) is None  # RFC 6238 5.2
    assert f.verify(code, NOW + 5) is None


def test_scratch_code_works_once():
    f, _ = make_file()
    code = f.scratch_codes[0]
    assert f.verify(code, NOW) == "scratch"
    assert f.verify(code, NOW) is None
    assert len(f.scratch_codes) == 2


@pytest.mark.parametrize("bad", ["", "12345", "1234567", "abcdef", "123 45", "000000"])
def test_garbage_codes_rejected(bad):
    f, secret = make_file()
    if bad == "000000" and totp.totp(secret, NOW) == "000000":
        pytest.skip("astronomically unlikely collision")
    assert f.verify(bad, NOW) is None


def test_file_roundtrip_preserves_state():
    f, secret = make_file()
    f.verify(totp.totp(secret, NOW), NOW)
    f.verify(f.scratch_codes[0], NOW)
    text = f.render()
    assert text.splitlines()[0] == f.secret_b32
    assert '" TOTP_AUTH' in text and '" WINDOW_SIZE 3' in text
    again = totp.GoogleAuthFile.parse(text)
    assert again.used_counters == f.used_counters and again.scratch_codes == f.scratch_codes
    assert again.verify(totp.totp(secret, NOW), NOW) is None  # replay state survived the round trip


def test_parse_rejects_non_secret_first_line():
    with pytest.raises(ValueError):
        totp.GoogleAuthFile.parse("hello\n")


def test_scratch_codes_never_start_with_zero():
    """A leading zero makes pam_google_authenticator read the code as octal (see generate_scratch_codes)."""
    from nightmare_identity.totp import generate_scratch_codes

    for _ in range(2000):
        for code in generate_scratch_codes(5):
            assert len(code) == 8 and code[0] != "0" and code.isdigit()
