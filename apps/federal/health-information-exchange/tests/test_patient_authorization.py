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
        "HEALTH_CLINICIAN_TOKENS",
        json.dumps({
            "clinician-a-token": {"actor_id": "clinician-a", "organization_id": "clinic-a", "roles": ["CLINICIAN"]},
            "clinician-b-token": {"actor_id": "clinician-b", "organization_id": "clinic-b", "roles": ["CLINICIAN"]},
            "not-a-clinician-token": {"actor_id": "staff-a", "organization_id": "clinic-a", "roles": ["STAFF"]},
        }),
    )
    monkeypatch.setenv("HEALTH_PROVIDER_API_KEYS", json.dumps({"provider-a-token": "clinic-a", "provider-b-token": "clinic-b"}))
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


def grant_observation_consent(client, patient_token="patient-a-token"):
    from datetime import datetime, timedelta, timezone

    return client.post(
        "/api/v1/patients/demo-patient-a/consents",
        headers=auth(patient_token),
        json={
            "organization_id": "clinic-a",
            "resource_types": ["Observation"],
            "expires_at": (datetime.now(timezone.utc) + timedelta(days=1)).isoformat(),
        },
    )


def submit_resource(client, resource_type, resource_id):
    return client.post(
        "/api/v1/providers/clinic-a/patients/demo-patient-a/records",
        headers={"X-Provider-Key": "provider-a-token"},
        json={
            "resource": {
                "resourceType": resource_type,
                "id": resource_id,
                "subject": {"reference": "Patient/demo-patient-a"},
            }
        },
    )


def test_clinician_requires_clinician_role(client):
    response = client.get(
        "/api/v1/clinicians/patients/demo-patient-a/records",
        headers=auth("not-a-clinician-token"),
    )
    assert response.status_code == 401


def test_clinician_cannot_read_without_active_patient_consent(client):
    response = client.get(
        "/api/v1/clinicians/patients/demo-patient-a/records",
        headers=auth("clinician-a-token"),
    )
    assert response.status_code == 403


def test_clinician_reads_only_consented_resource_types_for_own_organization(client):
    assert grant_observation_consent(client).status_code == 201
    assert submit_resource(client, "Observation", "obs-1").status_code == 201
    assert submit_resource(client, "Condition", "condition-1").status_code == 201

    response = client.get(
        "/api/v1/clinicians/patients/demo-patient-a/records",
        headers=auth("clinician-a-token"),
    )
    assert response.status_code == 200
    assert [item["resource_type"] for item in response.json()["records"]] == ["Observation"]


def test_clinician_from_another_organization_cannot_use_existing_consent(client):
    assert grant_observation_consent(client).status_code == 201
    response = client.get(
        "/api/v1/clinicians/patients/demo-patient-a/records",
        headers=auth("clinician-b-token"),
    )
    assert response.status_code == 403


def test_provider_cannot_submit_a_record_for_another_patient_subject(client):
    response = client.post(
        "/api/v1/providers/clinic-a/patients/demo-patient-a/records",
        headers={"X-Provider-Key": "provider-a-token"},
        json={
            "resource": {
                "resourceType": "Observation",
                "id": "obs-wrong-subject",
                "subject": {"reference": "Patient/demo-patient-b"},
            }
        },
    )
    assert response.status_code == 422



def test_clinician_cannot_read_after_patient_revokes_consent(client):
    consent = grant_observation_consent(client)
    assert consent.status_code == 201
    consent_id = consent.json()["consent_id"]

    revoked = client.post(
        f"/api/v1/patients/demo-patient-a/consents/{consent_id}/revoke",
        headers=auth("patient-a-token"),
    )
    assert revoked.status_code == 200

    response = client.get(
        "/api/v1/clinicians/patients/demo-patient-a/records",
        headers=auth("clinician-a-token"),
    )
    assert response.status_code == 403


def test_clinician_cannot_read_with_expired_consent(client):
    from datetime import datetime, timedelta, timezone

    expired_at = (datetime.now(timezone.utc) - timedelta(days=1)).isoformat()
    with api.dbopen(api.EXCHANGE_DB) as db:
        db.execute(
            "INSERT INTO consents VALUES(?,?,?,?,?,NULL,?)",
            (
                "expired-consent",
                "demo-patient-a",
                "clinic-a",
                json.dumps(["Observation"]),
                expired_at,
                api.iso(),
            ),
        )

    response = client.get(
        "/api/v1/clinicians/patients/demo-patient-a/records",
        headers=auth("clinician-a-token"),
    )
    assert response.status_code == 403


def test_provider_cannot_write_under_another_provider_identity(client):
    response = client.post(
        "/api/v1/providers/clinic-a/patients/demo-patient-a/records",
        headers={"X-Provider-Key": "provider-b-token"},
        json={
            "resource": {
                "resourceType": "Observation",
                "id": "obs-wrong-provider",
                "subject": {"reference": "Patient/demo-patient-a"},
            }
        },
    )
    assert response.status_code == 403
