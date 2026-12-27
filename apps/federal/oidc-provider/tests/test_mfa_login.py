import base64
import hashlib
import os
import re
import time
from urllib.parse import urlparse, parse_qs

from fastapi.testclient import TestClient
from app import main as api
from app import mfa


def _b64u(value):
    return base64.urlsafe_b64encode(value).rstrip(b"=").decode()


def test_privileged_login_requires_mfa_and_completes_totp_challenge(tmp_path, monkeypatch):
    monkeypatch.setattr(api, "DB", str(tmp_path / "oidc.db"))
    monkeypatch.setattr(api, "KEY", str(tmp_path / "signing.pem"))
    monkeypatch.setattr(api, "ISSUER", "http://testserver/oidc")
    monkeypatch.setattr(api, "CLIENT_ID", "sehat-portal")
    monkeypatch.setenv("OIDC_REDIRECT_URIS", "http://testserver/callback")
    monkeypatch.setenv("OIDC_BOOTSTRAP_USERS", '[{"username":"demo.admin","password":"a-long-test-password","display_name":"Demo Admin","roles":["ADMIN"],"claims":{}}]')
    monkeypatch.setenv("OIDC_MFA_ENCRYPTION_KEY", base64.urlsafe_b64encode(os.urandom(32)).decode().rstrip("="))
    verifier = "b" * 64
    challenge = _b64u(hashlib.sha256(verifier.encode()).digest())

    with TestClient(api.app) as client:
        params = {"response_type":"code","client_id":"sehat-portal","redirect_uri":"http://testserver/callback","scope":"openid profile","state":"admin-state","nonce":"admin-nonce","code_challenge":challenge,"code_challenge_method":"S256"}
        page = client.get("/authorize", params=params)
        ticket = re.search(r'name="ticket" value="([^"]+)"', page.text).group(1)
        blocked = client.post("/login", data={"ticket":ticket,"username":"demo.admin","password":"a-long-test-password"})
        assert blocked.status_code == 403

        with api.connect() as db:
            user = db.execute("SELECT sub FROM users WHERE username='demo.admin'").fetchone()
            secret = mfa.new_secret()
            db.execute("INSERT INTO mfa_state(sub,secret,enabled,last_counter) VALUES(?,?,1,-1)", (user["sub"],mfa.encrypt_secret(secret)))

        page = client.get("/authorize", params=params)
        ticket = re.search(r'name="ticket" value="([^"]+)"', page.text).group(1)
        challenge_page = client.post("/login", data={"ticket":ticket,"username":"demo.admin","password":"a-long-test-password"})
        assert challenge_page.status_code == 200
        pending = re.search(r'name="pending" value="([^"]+)"', challenge_page.text).group(1)
        otp = mfa._code_at(secret, int(time.time() // 30))
        verified = client.post("/login/mfa", data={"pending":pending,"code":otp}, follow_redirects=False)
        assert verified.status_code == 303
        code = parse_qs(urlparse(verified.headers["location"]).query)["code"][0]
        token = client.post("/token", data={"grant_type":"authorization_code","client_id":"sehat-portal","redirect_uri":"http://testserver/callback","code":code,"code_verifier":verifier})
        assert token.status_code == 200
        claims = api.jwt.decode(token.json()["access_token"],api.PUBLIC,algorithms=["RS256"],issuer=api.ISSUER,audience=api.AUDIENCE)
        assert claims["roles"] == ["ADMIN"]
