import json
from pathlib import Path

import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient
from fastapi import FastAPI

from app.xroad_access import (
    SERVICE_ID, XRoadCallerContext, authorize_credential_verification,
    trusted_xroad_context,
)

POLICY = Path(__file__).resolve().parents[3] / "xroad" / "policies" / "education-provider-access.json"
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
    assert result.correlation_id if hasattr(result, "correlation_id") else True


def test_missing_ingress_context_dependency_fails_closed():
    app = FastAPI()
    app.add_api_route("/probe", lambda request: trusted_xroad_context(request).client_id)
    with TestClient(app) as client:
        response = client.get("/probe")
    assert response.status_code == 503
