"""Patient ownership and authorization regression tests for the synthetic HIE."""
import json

import pytest
from fastapi.testclient import TestClient

from app import health_exchange_main as api


@pytest.fixture()
def client(tmp_path, monkeypatch):
    monkeypatch.setattr(api, "EXCHANGE_DB", str(tmp_path / "exchange.db"))
    monkeypatch.setattr(api, "PROVIDER_DB", str(tmp_path / "provider.db"))
    monkeypatch.setenv(
        "HEALTH_PATIENT_TOKENS",
        json.dumps({
            "patient-a-token": "demo-patient-a",
            "patient-b-token": "demo-patient-b",
        }),
    )
    with TestClient(api.app) as test_client:
        yield test_client


def auth(token):
    return {"Authorization": f"Bearer {token}"}


@pytest.mark.parametrize(
    "path",
    [
        "/api/v1/patients/demo-patient-a/records",
        "/api/v1/patients/demo-patient-a/consents",
        "/api/v1/patients/demo-patient-a/access-history",
    ],
)
def test_patient_cannot_read_another_patients_resources(client, path):
    response = client.get(path, headers=auth("patient-b-token"))
    assert response.status_code == 403


def test_patient_cannot_revoke_another_patients_consent(client):
    response = client.post(
        "/api/v1/patients/demo-patient-a/consents/not-their-consent/revoke",
        headers=auth("patient-b-token"),
    )
    assert response.status_code == 403


def test_patient_endpoints_require_a_valid_bearer_token(client):
    for path in (
        "/api/v1/patients/demo-patient-a/records",
        "/api/v1/patients/demo-patient-a/consents",
        "/api/v1/patients/demo-patient-a/access-history",
    ):
        assert client.get(path).status_code == 401
        assert client.get(path, headers=auth("unknown-token")).status_code == 401


def test_npi_route_is_bound_to_linked_patient_owner(client):
    npi = "npi-demo-" + "a" * 32
    with api.dbopen(api.EXCHANGE_DB) as db:
        db.execute(
            "INSERT INTO identity_links VALUES(?,?,?)",
            (npi, "demo-patient-a", api.iso()),
        )

    path = f"/api/v1/patients/{npi}/records"
    assert client.get(path, headers=auth("patient-a-token")).status_code == 200
    assert client.get(path, headers=auth("patient-b-token")).status_code == 403
