import json

from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app import balochistan_civil_main as civil
from app.balochistan_civil_models import BalochistanCivilBase


def auth(token="provincial-demo-token"):
    return {"Authorization": f"Bearer {token}"}


def birth_payload(**overrides):
    payload = {
        "event_type": "BIRTH",
        "local_government_code": "LG-DEMO-QTA",
        "event_date": "2024-05-10",
        "event_place": "Quetta (Demo)",
        "subject_name": "Synthetic Child",
        "mother_or_bride_name": "Synthetic Parent",
        "applicant_name": "Synthetic Applicant",
        "applicant_relationship": "PARENT",
    }
    payload.update(overrides)
    return payload


def test_civil_registration_api_contract_and_workflow(monkeypatch):
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    monkeypatch.setattr(civil, "engine", engine)
    monkeypatch.setattr(
        civil,
        "SessionLocal",
        sessionmaker(bind=engine, autoflush=False, autocommit=False),
    )
    monkeypatch.setenv(
        "BALOCHISTAN_CIVIL_DEMO_USERS",
        json.dumps({
            "provincial-demo-token": {"subject": "provincial-admin", "role": "PROVINCIAL_ADMIN"},
            "registrar-demo-token": {
                "subject": "registrar-quetta", "role": "REGISTRAR",
                "office_code": "LG-DEMO-QTA",
            },
            "auditor-demo-token": {
                "subject": "auditor-quetta", "role": "AUDITOR",
                "office_code": "LG-DEMO-QTA",
            },
            "other-district-token": {
                "subject": "district-admin-other", "role": "DISTRICT_ADMIN",
                "district_code": "BA-SYN-GWD",
            },
        }),
    )
    try:
        BalochistanCivilBase.metadata.create_all(bind=engine)
        with TestClient(civil.app) as client:
            offices = client.get("/api/v1/balochistan/local-government-offices")
            assert offices.status_code == 200
            assert offices.json()
            assert all(x["data_classification"] == "SYNTHETIC" for x in offices.json())

            assert client.post(
                "/api/v1/balochistan/civil-registrations", json=birth_payload()
            ).status_code == 401

            assert client.post(
                "/api/v1/balochistan/civil-registrations",
                headers=auth(), json=birth_payload(local_government_code="UNKNOWN"),
            ).status_code == 422

            assert client.post(
                "/api/v1/balochistan/civil-registrations",
                headers=auth("auditor-demo-token"), json=birth_payload(),
            ).status_code == 403

            assert client.post(
                "/api/v1/balochistan/civil-registrations",
                headers=auth("other-district-token"), json=birth_payload(),
            ).status_code == 403

            created = client.post(
                "/api/v1/balochistan/civil-registrations",
                headers=auth("registrar-demo-token"), json=birth_payload(),
            )
            assert created.status_code == 201
            record = created.json()
            assert record["status"] == "SUBMITTED"
            assert record["data_classification"] == "SYNTHETIC"
            record_id = record["registration_id"]

            started = client.post(
                f"/api/v1/balochistan/civil-registrations/{record_id}/workflow",
                headers=auth("registrar-demo-token"),
                json={"action": "START_REVIEW", "actor": "forged-actor"},
            )
            assert started.status_code == 200
            assert started.json()["status"] == "UNDER_REVIEW"

            approved = client.post(
                f"/api/v1/balochistan/civil-registrations/{record_id}/workflow",
                headers=auth(), json={"action": "APPROVE"},
            )
            assert approved.status_code == 200
            assert approved.json()["status"] == "APPROVED"

            issued = client.post(
                f"/api/v1/balochistan/civil-registrations/{record_id}/workflow",
                headers=auth(), json={"action": "ISSUE_CERTIFICATE"},
            )
            assert issued.status_code == 200
            assert issued.json()["status"] == "CERTIFICATE_ISSUED"
            assert issued.json()["certificate_number"].startswith("BA-DEMO-BRC-")

            history = client.get(
                f"/api/v1/balochistan/civil-registrations/{record_id}/history",
                headers=auth(),
            )
            assert history.status_code == 200
            assert [x["new_status"] for x in history.json()] == [
                "SUBMITTED", "UNDER_REVIEW", "APPROVED", "CERTIFICATE_ISSUED"
            ]
            assert history.json()[1]["actor"] == "registrar-quetta"
            assert history.json()[1]["actor"] != "forged-actor"

            invalid = client.post(
                f"/api/v1/balochistan/civil-registrations/{record_id}/workflow",
                headers=auth(), json={"action": "ISSUE_CERTIFICATE"},
            )
            assert invalid.status_code == 409
    finally:
        engine.dispose()
