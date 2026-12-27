import base64
import hashlib
import re
from urllib.parse import urlparse, parse_qs
from fastapi.testclient import TestClient
from app import main as api


def b64u(value):
    return base64.urlsafe_b64encode(value).rstrip(b"=").decode()


def test_production_mode_fails_closed_until_supported_deployment_exists(monkeypatch):
    monkeypatch.setattr(api, "DEPLOYMENT_ENV", "production")
    try:
        api.initialize()
        assert False, "production startup must be rejected"
    except RuntimeError as exc:
        assert "Production startup is disabled" in str(exc)


def test_discovery_and_jwks(tmp_path, monkeypatch):
    monkeypatch.setattr(api, "DB", str(tmp_path / "oidc.db"))
    monkeypatch.setattr(api, "KEY", str(tmp_path / "signing.pem"))
    monkeypatch.setattr(api, "ISSUER", "http://testserver/oidc")
    monkeypatch.setenv("OIDC_BOOTSTRAP_USERS", "[]")
    with TestClient(api.app) as client:
        discovery = client.get("/.well-known/openid-configuration").json()
        keys = client.get("/.well-known/jwks.json").json()["keys"]
        assert discovery["issuer"] == "http://testserver/oidc"
        assert discovery["code_challenge_methods_supported"] == ["S256"]
        assert keys[0]["alg"] == "RS256"
        assert keys[0]["kid"]


def test_authorization_code_pkce_single_use_and_token_claims(tmp_path, monkeypatch):
    monkeypatch.setattr(api, "DB", str(tmp_path / "oidc.db"))
    monkeypatch.setattr(api, "KEY", str(tmp_path / "signing.pem"))
    monkeypatch.setattr(api, "ISSUER", "http://testserver/oidc")
    monkeypatch.setattr(api, "CLIENT_ID", "sehat-portal")
    monkeypatch.setattr(api, "AUDIENCE", "pakistan-xroad-apis")
    monkeypatch.setenv("OIDC_REDIRECT_URIS", "http://testserver/callback")
    monkeypatch.setenv("OIDC_BOOTSTRAP_USERS", '[{"username":"demo.patient","password":"a-long-test-password","display_name":"Demo Patient","roles":["PATIENT"],"claims":{"npi":"npi-demo-123"}}]')
    verifier = "a" * 64
    challenge = b64u(hashlib.sha256(verifier.encode()).digest())
    with TestClient(api.app) as client:
        params = {"response_type":"code","client_id":"sehat-portal","redirect_uri":"http://testserver/callback","scope":"openid profile","state":"state-value","nonce":"nonce-value","code_challenge":challenge,"code_challenge_method":"S256"}
        page = client.get("/authorize",params=params)
        assert page.status_code == 200
        assert 'action="/oidc/login"' in page.text
        ticket = re.search(r'name="ticket" value="([^"]+)"',page.text).group(1)
        response = client.post("/login",data={"ticket":ticket,"username":"demo.patient","password":"a-long-test-password"},follow_redirects=False)
        assert response.status_code == 303
        code = parse_qs(urlparse(response.headers["location"]).query)["code"][0]
        bad = client.post("/token",data={"grant_type":"authorization_code","client_id":"sehat-portal","redirect_uri":"http://testserver/callback","code":code,"code_verifier":"wrong-verifier"})
        assert bad.status_code == 400
        good = client.post("/token",data={"grant_type":"authorization_code","client_id":"sehat-portal","redirect_uri":"http://testserver/callback","code":code,"code_verifier":verifier})
        assert good.status_code == 200
        payload = api.jwt.decode(good.json()["access_token"],api.PUBLIC,algorithms=["RS256"],issuer=api.ISSUER,audience=api.AUDIENCE)
        assert payload["roles"] == ["PATIENT"]
        assert payload["npi"] == "npi-demo-123"
        assert good.json()["token_type"] == "Bearer"
        replay = client.post("/token",data={"grant_type":"authorization_code","client_id":"sehat-portal","redirect_uri":"http://testserver/callback","code":code,"code_verifier":verifier})
        assert replay.status_code == 400
        refresh_token = good.json()["refresh_token"]
        rotated = client.post("/token",data={"grant_type":"refresh_token","client_id":"sehat-portal","refresh_token":refresh_token})
        assert rotated.status_code == 200
        refresh_replay = client.post("/token",data={"grant_type":"refresh_token","client_id":"sehat-portal","refresh_token":refresh_token})
        assert refresh_replay.status_code == 400


def test_redirect_uri_must_be_registered(tmp_path, monkeypatch):
    monkeypatch.setattr(api, "DB", str(tmp_path / "oidc.db"))
    monkeypatch.setattr(api, "KEY", str(tmp_path / "signing.pem"))
    monkeypatch.setenv("OIDC_BOOTSTRAP_USERS", "[]")
    with TestClient(api.app) as client:
        response = client.get("/authorize",params={"response_type":"code","client_id":"sehat-portal","redirect_uri":"https://attacker.invalid/callback","scope":"openid","state":"s","nonce":"n","code_challenge":"x"*43,"code_challenge_method":"S256"})
        assert response.status_code == 400

def test_confidential_client_credentials_issue_service_token(tmp_path, monkeypatch):
    import base64
    monkeypatch.setattr(api, "DB", str(tmp_path / "oidc.db"))
    monkeypatch.setattr(api, "KEY", str(tmp_path / "signing.pem"))
    monkeypatch.setattr(api, "ISSUER", "http://testserver/oidc")
    monkeypatch.setattr(api, "AUDIENCE", "pakistan-xroad-apis")
    monkeypatch.setenv("OIDC_BOOTSTRAP_USERS", "[]")
    secret = "client-secret-with-more-than-32-characters"
    monkeypatch.setenv("OIDC_CONFIDENTIAL_CLIENTS", '[{"client_id":"hie-provider-demo","client_secret":"' + secret + '","roles":["PROVIDER"],"claims":{"provider_id":"demo-provider-1"}}]')
    basic = base64.b64encode(("hie-provider-demo:" + secret).encode()).decode()
    with TestClient(api.app) as client:
        response = client.post("/token",data={"grant_type":"client_credentials","scope":"xroad.service"},headers={"Authorization":"Basic "+basic})
        assert response.status_code == 200
        claims = api.jwt.decode(response.json()["access_token"],api.PUBLIC,algorithms=["RS256"],issuer=api.ISSUER,audience=api.AUDIENCE)
        assert claims["sub"] == "service:hie-provider-demo"
        assert claims["roles"] == ["PROVIDER"]
        assert claims["provider_id"] == "demo-provider-1"
        assert "id_token" not in response.json()
        bad = base64.b64encode(b"hie-provider-demo:incorrect-secret-value-long-enough").decode()
        assert client.post("/token",data={"grant_type":"client_credentials"},headers={"Authorization":"Basic "+bad}).status_code == 401


def test_signing_key_rotation_publishes_old_and_new_keys_and_accepts_old_token(tmp_path, monkeypatch):
    monkeypatch.setattr(api, "DB", str(tmp_path / "oidc.db"))
    monkeypatch.setattr(api, "KEY", str(tmp_path / "signing.pem"))
    monkeypatch.setattr(api, "ISSUER", "http://testserver/oidc")
    monkeypatch.setattr(api, "AUDIENCE", "pakistan-xroad-apis")
    monkeypatch.setenv("OIDC_PREVIOUS_SIGNING_KEYS", "")
    monkeypatch.setenv("OIDC_BOOTSTRAP_USERS", "[]")
    with TestClient(api.app) as client:
        old_kid = api.KID
        old_jti = "rotation-session"
        old_exp = int(api.time.time()) + 300
        old_token = api.sign({"iss": api.ISSUER, "sub": "rotation-test", "aud": api.AUDIENCE, "iat": int(api.time.time()), "exp": old_exp, "jti": old_jti, "roles": ["PATIENT"]})
        with api.connect() as db:
            db.execute("INSERT INTO access_sessions VALUES(?,?,?,?,0)", (old_jti, "rotation-test", api.CLIENT_ID, old_exp))
        archive, new_kid = api.rotate_signing_key(str(tmp_path / "keys"))
        assert new_kid != old_kid
        monkeypatch.setenv("OIDC_PREVIOUS_SIGNING_KEYS", archive)
        api.initialize()
        published = {key["kid"] for key in client.get("/.well-known/jwks.json").json()["keys"]}
        assert published == {old_kid, new_kid}
        assert client.get("/userinfo", headers={"Authorization": "Bearer " + old_token}).status_code == 200
        new_token = api.sign({"iss": api.ISSUER, "sub": "new-token", "aud": api.AUDIENCE, "iat": int(api.time.time()), "exp": int(api.time.time()) + 300})
        assert api.jwt.get_unverified_header(new_token)["kid"] == new_kid


def test_authentication_and_token_endpoints_reject_oversized_form_bodies(tmp_path, monkeypatch):
    monkeypatch.setattr(api, "DB", str(tmp_path / "oidc.db"))
    monkeypatch.setattr(api, "KEY", str(tmp_path / "signing.pem"))
    monkeypatch.setenv("OIDC_BOOTSTRAP_USERS", "[]")
    secret = "introspection-client-secret-longer-than-32-bytes"
    monkeypatch.setenv(
        "OIDC_CONFIDENTIAL_CLIENTS",
        '[{"client_id":"introspection-test","client_secret":"' + secret + '","roles":["API_INTROSPECTOR"]}]',
    )
    basic = base64.b64encode(("introspection-test:" + secret).encode()).decode()
    headers = {
        "Authorization": "Basic " + basic,
        "Content-Type": "application/x-www-form-urlencoded",
    }
    with TestClient(api.app) as client:
        for endpoint in ("/login", "/login/mfa", "/token", "/introspect", "/revoke"):
            response = client.post(endpoint, content="x" * 65537, headers=headers)
            assert response.status_code == 413
        unsupported = client.post(
            "/introspect",
            content="token=anything",
            headers={**headers, "Content-Type": "text/plain"},
        )
        assert unsupported.status_code == 415
        too_many_fields = client.post(
            "/token",
            content="&".join(f"field{i}=x" for i in range(65)),
            headers={"Content-Type": "application/x-www-form-urlencoded"},
        )
        assert too_many_fields.status_code == 400


def test_public_client_can_revoke_only_its_own_tokens(tmp_path, monkeypatch):
    monkeypatch.setattr(api, "DB", str(tmp_path / "oidc.db"))
    monkeypatch.setattr(api, "KEY", str(tmp_path / "signing.pem"))
    monkeypatch.setattr(api, "ISSUER", "http://testserver/oidc")
    monkeypatch.setattr(api, "CLIENT_ID", "sehat-portal")
    monkeypatch.setattr(api, "AUDIENCE", "pakistan-xroad-apis")
    monkeypatch.setenv("OIDC_REDIRECT_URIS", "http://testserver/student/")
    monkeypatch.setenv("OIDC_BOOTSTRAP_USERS", '[{"username":"student","password":"a-long-test-password","display_name":"Synthetic Student","roles":["STUDENT"],"claims":{"education_role":"STUDENT","student_ref":"SYN-STU-0001"}}]')
    verifier = "b" * 64
    challenge = b64u(hashlib.sha256(verifier.encode()).digest())
    with TestClient(api.app) as client:
        params = {"response_type":"code","client_id":"sehat-portal","redirect_uri":"http://testserver/student/","scope":"openid profile","state":"s","nonce":"n","code_challenge":challenge,"code_challenge_method":"S256"}
        page = client.get("/authorize",params=params)
        ticket = re.search(r'name="ticket" value="([^"]+)"',page.text).group(1)
        redirect = client.post("/login",data={"ticket":ticket,"username":"student","password":"a-long-test-password"},follow_redirects=False)
        code = parse_qs(urlparse(redirect.headers["location"]).query)["code"][0]
        tokens = client.post("/token",data={"grant_type":"authorization_code","client_id":"sehat-portal","redirect_uri":"http://testserver/student/","code":code,"code_verifier":verifier}).json()
        denied = client.post("/revoke",data={"client_id":"another-public-client","token":tokens["refresh_token"]})
        assert denied.status_code == 401
        revoked_access = client.post("/revoke",data={"client_id":"sehat-portal","token":tokens["access_token"]})
        assert revoked_access.status_code == 200
        assert client.get("/userinfo",headers={"Authorization":"Bearer "+tokens["access_token"]}).status_code == 401
        revoked_refresh = client.post("/revoke",data={"client_id":"sehat-portal","token":tokens["refresh_token"]})
        assert revoked_refresh.status_code == 200
        assert client.post("/token",data={"grant_type":"refresh_token","client_id":"sehat-portal","refresh_token":tokens["refresh_token"]}).status_code == 400
