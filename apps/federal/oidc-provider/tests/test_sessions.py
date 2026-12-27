import base64
import json

from fastapi.testclient import TestClient
from app import main as api


def test_machine_access_session_introspection_and_revocation(tmp_path, monkeypatch):
    monkeypatch.setattr(api, "DB", str(tmp_path / "oidc.db"))
    monkeypatch.setattr(api, "KEY", str(tmp_path / "signing.pem"))
    monkeypatch.setattr(api, "ISSUER", "http://testserver/oidc")
    monkeypatch.setattr(api, "AUDIENCE", "pakistan-xroad-apis")
    secret = "synthetic-machine-secret-with-at-least-32-bytes"
    monkeypatch.setenv("OIDC_CONFIDENTIAL_CLIENTS", json.dumps([{"client_id":"registry-adapter","client_secret":secret,"roles":["REGISTRY_ADAPTER"],"claims":{"service_name":"synthetic-registry"}}]))
    monkeypatch.setenv("OIDC_BOOTSTRAP_USERS", "[]")
    auth = "Basic " + base64.b64encode(("registry-adapter:"+secret).encode()).decode()

    with TestClient(api.app) as client:
        token_response = client.post("/token", data={"grant_type":"client_credentials","scope":"xroad.service"}, headers={"Authorization":auth})
        assert token_response.status_code == 200
        access = token_response.json()["access_token"]

        userinfo_before = client.get("/userinfo", headers={"Authorization":"Bearer "+access})
        assert userinfo_before.status_code == 200
        active = client.post("/introspect", data={"token":access}, headers={"Authorization":auth})
        assert active.status_code == 200
        assert active.json()["active"] is True
        assert active.json()["sub"] == "service:registry-adapter"
        assert active.headers["cache-control"] == "no-store"

        revoked = client.post("/revoke", data={"token":access}, headers={"Authorization":auth})
        assert revoked.status_code == 200
        inactive = client.post("/introspect", data={"token":access}, headers={"Authorization":auth})
        assert inactive.status_code == 200
        assert inactive.json() == {"active":False}
        userinfo_after = client.get("/userinfo", headers={"Authorization":"Bearer "+access})
        assert userinfo_after.status_code == 401


def test_introspection_requires_confidential_client_authentication(tmp_path, monkeypatch):
    monkeypatch.setattr(api, "DB", str(tmp_path / "oidc.db"))
    monkeypatch.setattr(api, "KEY", str(tmp_path / "signing.pem"))
    monkeypatch.setenv("OIDC_CONFIDENTIAL_CLIENTS", "[]")
    monkeypatch.setenv("OIDC_BOOTSTRAP_USERS", "[]")
    with TestClient(api.app) as client:
        response = client.post("/introspect", data={"token":"not-a-token"})
        assert response.status_code == 401
