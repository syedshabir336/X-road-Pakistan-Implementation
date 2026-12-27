import base64
import os

import pytest

from app import mfa


def test_totp_matches_rfc6238_sha1_vector():
    # RFC 6238 test secret, with six digits and a 30-second period.
    secret = base64.b32encode(b"12345678901234567890").decode().rstrip("=")
    assert mfa._code_at(secret, 1) == "287082"


def test_totp_window_and_replay_protection():
    secret = mfa.new_secret()
    now = 1_700_000_010
    counter = int(now // 30)
    code = mfa._code_at(secret, counter)
    assert mfa.verify_totp(secret, code, now=now) == counter
    assert mfa.verify_totp(secret, code, now=now, last_counter=counter) is None


def test_secret_encryption_requires_stable_key(monkeypatch):
    key = base64.urlsafe_b64encode(os.urandom(32)).decode().rstrip("=")
    monkeypatch.setenv("OIDC_MFA_ENCRYPTION_KEY", key)
    secret = mfa.new_secret()
    envelope = mfa.encrypt_secret(secret)
    assert envelope != secret
    assert mfa.decrypt_secret(envelope) == secret
    monkeypatch.setenv("OIDC_MFA_ENCRYPTION_KEY", base64.urlsafe_b64encode(os.urandom(32)).decode().rstrip("="))
    with pytest.raises(ValueError):
        mfa.decrypt_secret(envelope)


def test_recovery_codes_are_hashed_and_single_use_is_caller_enforced():
    codes, hashes = mfa.new_recovery_codes(3)
    assert len(codes) == len(hashes) == 3
    assert codes[0] not in hashes
    assert mfa.verify_recovery_code(codes[0], hashes) == 0
    assert mfa.verify_recovery_code(codes[0], hashes[1:]) is None


def test_recovery_count_is_bounded():
    with pytest.raises(ValueError):
        mfa.new_recovery_codes(21)
