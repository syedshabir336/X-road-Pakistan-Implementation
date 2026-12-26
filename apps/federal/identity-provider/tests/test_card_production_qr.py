import pytest

from app.card_production import _decode, _qr


def test_qr_credential_is_signed_and_contains_only_synthetic_references(monkeypatch):
    monkeypatch.setenv("SYNTHETIC_CARD_QR_SECRET", "unit-test-key-with-at-least-32-bytes-long")
    token = _qr("request-demo-123", "CARD-SYN-DEMO123")
    payload = _decode(token)
    assert payload == {
        "v": 1,
        "synthetic": True,
        "request_id": "request-demo-123",
        "card_reference": "CARD-SYN-DEMO123",
    }


def test_qr_credential_rejects_tampering(monkeypatch):
    monkeypatch.setenv("SYNTHETIC_CARD_QR_SECRET", "unit-test-key-with-at-least-32-bytes-long")
    token = _qr("request-demo-123", "CARD-SYN-DEMO123")
    body, signature = token.split(".", 1)
    changed = body + "." + ("A" if signature[0] != "A" else "B") + signature[1:]
    with pytest.raises(Exception):
        _decode(changed)


def test_qr_signing_requires_a_configured_secret(monkeypatch):
    monkeypatch.delenv("SYNTHETIC_CARD_QR_SECRET", raising=False)
    with pytest.raises(Exception):
        _qr("request-demo-123", "CARD-SYN-DEMO123")
