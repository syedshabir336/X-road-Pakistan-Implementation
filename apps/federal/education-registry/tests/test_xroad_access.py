from pathlib import Path

from fastapi.testclient import TestClient
from fastapi import FastAPI, Depends

from app.main import app
from app.xroad_access import (
    SERVICE_ID, XRoadCallerContext, authorize_credential_verification,
    trusted_xroad_context,
)

POLICY = Path(__file__).resolve().parents[4] / "xroad" / "policies" / "education-provider-access.json"
CLIENT = "PAKISTAN-FUTURE/PROV/EDUCATION-SINDH/EDUCATION"
PURPOSE = "Synthetic credential status check for a user-requested education workflow."


def ctx(client=CLIENT, verified=True, service=SERVICE_ID):
    return XRoadCallerContext(client, service, verified, "corr-synthetic-001")


def test_missing_context_denied():
    result = authorize_credential_verification(None, PURPOSE, "cred-1", POLICY)
    assert not result.allowed and result.reason == "missing_trusted_context"


def test_untrusted_context_denied():
    result = authorize_credential_verification(ctx(verified=False), PURPOSE, "cred-1", POLICY)
    assert not result.allowed


def test_unallowlisted_client_denied():
    result = authorize_credential_verification(ctx("PAKISTAN-FUTURE/PROV/UNKNOWN/EDUCATION"), PURPOSE, "cred-1", POLICY)
    assert not result.allowed and result.reason == "client_not_allowlisted"


def test_missing_or_wrong_purpose_denied():
    assert not authorize_credential_verification(ctx(), None, "cred-1", POLICY).allowed
    assert not authorize_credential_verification(ctx(), "unrelated", "cred-1", POLICY).allowed


def test_wrong_service_denied():
    result = authorize_credential_verification(ctx(service="other-service"), PURPOSE, "cred-1", POLICY)
    assert not result.allowed


def test_multi_record_scope_denied():
    result = authorize_credential_verification(ctx(), PURPOSE, "../all", POLICY)
    assert not result.allowed and result.reason == "invalid_single_record_scope"


def test_allowlisted_single_record_request_allowed():
    result = authorize_credential_verification(ctx(), PURPOSE, "synthetic-credential-001", POLICY)
    assert result.allowed
    assert result.decision == "ALLOW"
    assert result.resource_ref == "synthetic-credential-001"
    assert result.correlation_id == "corr-synthetic-001"


def test_missing_ingress_context_dependency_fails_closed():
    app = FastAPI()
    app.add_api_route("/probe", lambda: "ok", dependencies=[Depends(trusted_xroad_context)])
    with TestClient(app) as client:
        response = client.get("/probe")
    assert response.status_code == 503


def test_client_supplied_xroad_header_cannot_authenticate_request():
    with TestClient(app) as client:
        response = client.get(
            "/api/v1/education/credentials/synthetic-credential-001/public-verification",
            headers={
                "X-Road-Client": CLIENT,
                "X-Road-Purpose": PURPOSE,
            },
        )
    assert response.status_code == 503
    assert response.json()["detail"] == "Trusted X-Road ingress is not configured"


def test_private_ingress_token_binds_forwarded_xroad_identity(monkeypatch):
    monkeypatch.setenv("EDUCATION_XROAD_INGRESS_TOKEN", "test-only-ingress-secret-0123456789-abcdef")
    with TestClient(app) as client:
        response = client.get(
            "/api/v1/education/credentials/synthetic-credential-001/public-verification",
            headers={
                "X-Trusted-Ingress-Token": "test-only-ingress-secret-0123456789-abcdef",
                "X-Road-Client": CLIENT,
                "X-Road-Service": SERVICE_ID,
                "X-Road-Id": "test-correlation-001",
                "X-Road-Purpose": PURPOSE,
            },
        )
    # The trusted context passed authorization; this synthetic fixture has no
    # matching credential, so the provider correctly returns 404, not 503/403.
    assert response.status_code == 404


def test_untrusted_ingress_token_cannot_bind_xroad_identity(monkeypatch):
    monkeypatch.setenv("EDUCATION_XROAD_INGRESS_TOKEN", "expected-secret-0123456789-abcdef")
    with TestClient(app) as client:
        response = client.get(
            "/api/v1/education/credentials/synthetic-credential-001/public-verification",
            headers={
                "X-Trusted-Ingress-Token": "attacker-supplied-0123456789-abcdef",
                "X-Road-Client": CLIENT,
                "X-Road-Service": SERVICE_ID,
                "X-Road-Purpose": PURPOSE,
            },
        )
    assert response.status_code == 503
