"""TOTP primitives for the OIDC provider's privileged-account MFA flow.

Secrets are encrypted with AES-256-GCM using OIDC_MFA_ENCRYPTION_KEY (base64
of 32 random bytes). Never use an ephemeral key: losing it requires MFA reset.
"""
import base64
import hashlib
import hmac
import os
import secrets
import struct
import time
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

_PERIOD = 30
_DIGITS = 6
_WINDOW = 1
_ISSUER = "Pakistan X-Road Prototype"


def _encryption_key():
    raw = os.environ.get("OIDC_MFA_ENCRYPTION_KEY", "")
    try:
        key = base64.urlsafe_b64decode(raw + "=" * (-len(raw) % 4))
    except Exception as exc:
        raise RuntimeError("OIDC_MFA_ENCRYPTION_KEY must be base64url-encoded 32-byte key material") from exc
    if len(key) != 32:
        raise RuntimeError("OIDC_MFA_ENCRYPTION_KEY must decode to exactly 32 bytes")
    return key


def new_secret():
    """Return a cryptographically random 160-bit Base32 TOTP secret."""
    return base64.b32encode(secrets.token_bytes(20)).decode("ascii").rstrip("=")


def provisioning_uri(secret, account):
    from urllib.parse import quote, urlencode
    label = quote(f"{_ISSUER}:{account}", safe="")
    query = urlencode({"secret": secret, "issuer": _ISSUER, "algorithm": "SHA1",
                       "digits": _DIGITS, "period": _PERIOD})
    return f"otpauth://totp/{label}?{query}"


def encrypt_secret(secret):
    nonce = secrets.token_bytes(12)
    ciphertext = AESGCM(_encryption_key()).encrypt(nonce, secret.encode("ascii"), b"oidc-totp-v1")
    return base64.urlsafe_b64encode(nonce + ciphertext).decode("ascii")


def decrypt_secret(envelope):
    try:
        raw = base64.urlsafe_b64decode(envelope.encode("ascii"))
        return AESGCM(_encryption_key()).decrypt(raw[:12], raw[12:], b"oidc-totp-v1").decode("ascii")
    except Exception as exc:
        raise ValueError("Invalid or unauthentic MFA secret envelope") from exc


def _code_at(secret, counter):
    key = base64.b32decode(secret + "=" * (-len(secret) % 8), casefold=True)
    digest = hmac.new(key, struct.pack(">Q", counter), hashlib.sha1).digest()
    offset = digest[-1] & 0x0F
    value = struct.unpack(">I", digest[offset:offset + 4])[0] & 0x7FFFFFFF
    return f"{value % (10 ** _DIGITS):0{_DIGITS}d}"


def verify_totp(secret, code, *, now=None, last_counter=-1):
    """Return matched counter, or None; rejects already-used time steps."""
    if not isinstance(code, str) or len(code) != _DIGITS or not code.isascii() or not code.isdigit():
        return None
    counter = int((time.time() if now is None else now) // _PERIOD)
    for candidate in range(counter - _WINDOW, counter + _WINDOW + 1):
        if candidate > last_counter and hmac.compare_digest(_code_at(secret, candidate), code):
            return candidate
    return None


def new_recovery_codes(count=10):
    """Return plaintext codes once and scrypt hashes suitable for DB storage."""
    if not 1 <= count <= 20:
        raise ValueError("Recovery code count must be between 1 and 20")
    codes = [secrets.token_hex(16).upper() for _ in range(count)]
    return codes, [hashlib.scrypt(code.encode(), salt=b"oidc-mfa-recovery-v1", n=2**14, r=8, p=1, dklen=32).hex() for code in codes]


def verify_recovery_code(code, hashes):
    """Return the matching hash index; callers must atomically delete that row."""
    if not isinstance(code, str) or len(code) != 32:
        return None
    candidate = hashlib.scrypt(code.upper().encode(), salt=b"oidc-mfa-recovery-v1",
                               n=2**14, r=8, p=1, dklen=32).hex()
    for index, stored in enumerate(hashes):
        if hmac.compare_digest(candidate, stored):
            return index
    return None
