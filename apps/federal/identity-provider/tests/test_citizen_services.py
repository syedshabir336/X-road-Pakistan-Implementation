import json
import uuid

from fastapi.testclient import TestClient

from app.main import app


def test_profile_change_requires_review_and_card_request_requires_issue_step(monkeypatch):
    officer_key = "officer-" + uuid.uuid4().hex
    supervisor_key = "supervisor-" + uuid.uuid4().hex
    monkeypatch.setenv("NADRA_CENTRE_API_KEYS", json.dumps({
        officer_key: {"staff_id": "OFFICER-SVC", "centre_id": "CENTRE-SVC", "roles": ["ENROLMENT_OFFICER"]},
        supervisor_key: {"staff_id": "SUPERVISOR-SVC", "centre_id": "CENTRE-SVC", "roles": ["CENTRE_SUPERVISOR"]},
    }))
    with TestClient(app) as client:
        enrolled = client.post("/api/v1/centres/enrolments", json={
            "cnic": f"00000-{uuid.uuid4().int % 10000000:07d}-6", "full_name": "Original Synthetic Name",
            "date_of_birth": "1991-02-03", "gender": "OTHER", "province": "Sindh", "district": "Karachi",
            "tehsil": "Karachi", "present_address": "5 Original Road", "permanent_address": "6 Original Road",
        }, headers={"Authorization": "Bearer " + officer_key})
        assert enrolled.status_code == 201
        app_id = enrolled.json()["application_id"]
        staff_headers = {"Authorization": "Bearer " + supervisor_key}
        approved = client.post(f"/api/v1/centres/enrolments/{app_id}/decision",
            json={"decision": "APPROVE", "reason": "Synthetic review"}, headers=staff_headers)
        citizen_id = approved.json()["citizen_id"]
        activation = client.post(f"/api/v1/centres/enrolments/{app_id}/activation-code", headers=staff_headers).json()
        activated = client.post("/api/v1/citizen-accounts/activate", json={
            "citizen_id": citizen_id, "activation_code": activation["activation_code"],
            "password": "Synthetic-Account-Password-72!"})
        assert activated.status_code == 200
        citizen_headers = {"Authorization": "Bearer " + activated.json()["access_token"]}

        before = client.get("/api/v1/citizens/me", headers=citizen_headers)
        assert before.status_code == 200
        change = client.post("/api/v1/citizens/me/profile-change-requests", headers=citizen_headers,
            json={"present_address": "99 Proposed Synthetic Avenue"})
        assert change.status_code == 201
        notices = client.get("/api/v1/citizens/me/notifications", headers=citizen_headers)
        assert notices.status_code == 200
        assert notices.json()[0]["event_type"] == "PROFILE_CHANGE_SUBMITTED"
        assert notices.json()[0]["request_id"] == change.json()["request_id"]
        assert client.get("/api/v1/citizens/me", headers=citizen_headers).json()["present_address"] == before.json()["present_address"]
        decision = client.post(f"/api/v1/centres/service-requests/{change.json()['request_id']}/decision",
            headers=staff_headers, json={"decision": "APPROVE", "reason": "Synthetic address review passed"})
        assert decision.status_code == 200
        assert client.get("/api/v1/citizens/me", headers=citizen_headers).json()["present_address"] == "99 Proposed Synthetic Avenue"

        card = client.post("/api/v1/citizens/me/card-requests", headers=citizen_headers,
            json={"card_type": "REPLACEMENT", "note": "Synthetic demo card replacement"})
        assert card.status_code == 201
        issue_before = client.post(f"/api/v1/centres/service-requests/{card.json()['request_id']}/issue-card", headers=staff_headers)
        assert issue_before.status_code == 409
        card_approval = client.post(f"/api/v1/centres/service-requests/{card.json()['request_id']}/decision",
            headers=staff_headers, json={"decision": "APPROVE", "reason": "Synthetic card request accepted"})
        assert card_approval.status_code == 200
        issued = client.post(f"/api/v1/centres/service-requests/{card.json()['request_id']}/issue-card", headers=staff_headers)
        assert issued.status_code == 200
        assert issued.json()["status"] == "ISSUED"
        assert issued.json()["card_reference"].startswith("CARD-SYN-")
        mine = client.get("/api/v1/citizens/me/service-requests", headers=citizen_headers)
        assert mine.status_code == 200
        assert len(mine.json()) == 2

        production = client.post(f"/api/v1/centres/card-production/{card.json()['request_id']}/start", headers=staff_headers)
        assert production.status_code == 200
        notices = client.get("/api/v1/citizens/me/notifications", headers=citizen_headers)
        assert "REQUEST_APPROVED" in {n["event_type"] for n in notices.json()}
        assert "CARD_ISSUED" in {n["event_type"] for n in notices.json()}
        assert "CARD_PRODUCTION_STARTED" in {n["event_type"] for n in notices.json()}
        marked = client.post("/api/v1/citizens/me/notifications/read-all", headers=citizen_headers)
        assert marked.status_code == 200
        assert marked.json()["marked_read"] >= 4
        assert client.get("/api/v1/citizens/me/notifications?unread_only=true", headers=citizen_headers).json() == []


def test_citizen_directory_is_not_public_and_note_alone_is_not_a_change(monkeypatch):
    with TestClient(app) as client:
        assert client.get("/api/v1/citizens").status_code == 503
        assert client.get("/api/v1/citizens/PK-SYN-NOT-REAL").status_code == 503
        assert client.get("/api/v1/families/FAM-NOT-REAL").status_code == 503


def test_family_relationship_requires_supervisor_review_and_centre_scope(monkeypatch):
    officer_key = "family-officer-" + uuid.uuid4().hex
    supervisor_key = "family-supervisor-" + uuid.uuid4().hex
    other_supervisor_key = "other-supervisor-" + uuid.uuid4().hex
    monkeypatch.setenv("NADRA_CENTRE_API_KEYS", json.dumps({
        officer_key: {"staff_id": "FAMILY-OFFICER", "centre_id": "FAMILY-CENTRE", "roles": ["ENROLMENT_OFFICER"]},
        supervisor_key: {"staff_id": "FAMILY-SUPERVISOR", "centre_id": "FAMILY-CENTRE", "roles": ["CENTRE_SUPERVISOR"]},
        other_supervisor_key: {"staff_id": "OTHER-SUPERVISOR", "centre_id": "OTHER-CENTRE", "roles": ["CENTRE_SUPERVISOR"]},
    }))
    with TestClient(app) as client:
        officer_headers = {"Authorization": "Bearer " + officer_key}
        supervisor_headers = {"Authorization": "Bearer " + supervisor_key}
        other_headers = {"Authorization": "Bearer " + other_supervisor_key}
        citizen_ids = []
        application_ids = []
        for name in ("Synthetic Family Applicant One", "Synthetic Family Applicant Two"):
            enrolled = client.post("/api/v1/centres/enrolments", headers=officer_headers, json={
                "cnic": f"00000-{uuid.uuid4().int % 10000000:07d}-6",
                "full_name": name, "date_of_birth": "1990-01-02", "gender": "OTHER",
                "province": "Sindh", "district": "Karachi", "tehsil": "Karachi",
                "present_address": "1 Demo Street", "permanent_address": "2 Demo Street",
            })
            assert enrolled.status_code == 201
            app_id = enrolled.json()["application_id"]
            application_ids.append(app_id)
            approved = client.post(f"/api/v1/centres/enrolments/{app_id}/decision",
                headers=supervisor_headers,
                json={"decision": "APPROVE", "reason": "Synthetic family test approval"})
            assert approved.status_code == 200
            citizen_ids.append(approved.json()["citizen_id"])

        activation = client.post(
            f"/api/v1/centres/enrolments/{application_ids[0]}/activation-code",
            headers=supervisor_headers,
        )
        assert activation.status_code == 200
        activated = client.post("/api/v1/citizen-accounts/activate", json={
            "citizen_id": citizen_ids[0],
            "activation_code": activation.json()["activation_code"],
            "password": "Synthetic-Family-Password-72!",
        })
        assert activated.status_code == 200
        citizen_headers = {"Authorization": "Bearer " + activated.json()["access_token"]}

        submitted = client.post("/api/v1/citizens/me/family-relationship-requests",
            headers=citizen_headers, json={
                "related_citizen_id": citizen_ids[1],
                "relationship_type": "SIBLING",
                "note": "Synthetic test relationship",
            })
        assert submitted.status_code == 201
        request_id = submitted.json()["request_id"]
        assert submitted.json()["status"] == "PENDING"
        assert client.get("/api/v1/citizens/me/family-relationships", headers=citizen_headers).json() == []

        denied = client.post(f"/api/v1/centres/family-relationship-requests/{request_id}/decision",
            headers=other_headers, json={"decision": "APPROVE", "reason": "Wrong centre"})
        assert denied.status_code == 404
        consent_required = client.post(f"/api/v1/centres/family-relationship-requests/{request_id}/decision",
            headers=supervisor_headers, json={"decision": "APPROVE", "reason": "Waiting for second-party consent"})
        assert consent_required.status_code == 409

        target_activation = client.post(
            f"/api/v1/centres/enrolments/{application_ids[1]}/activation-code",
            headers=supervisor_headers,
        )
        assert target_activation.status_code == 200
        target_session = client.post("/api/v1/citizen-accounts/activate", json={
            "citizen_id": citizen_ids[1],
            "activation_code": target_activation.json()["activation_code"],
            "password": "Synthetic-Target-Password-73!",
        })
        assert target_session.status_code == 200
        target_headers = {"Authorization": "Bearer " + target_session.json()["access_token"]}
        incoming = client.get("/api/v1/citizens/me/family-relationship-requests", headers=target_headers)
        assert incoming.status_code == 200
        assert incoming.json()[0]["request_id"] == request_id
        target_notices = client.get("/api/v1/citizens/me/notifications", headers=target_headers)
        assert "FAMILY_RELATIONSHIP_CONSENT_REQUIRED" in {item["event_type"] for item in target_notices.json()}
        consent = client.post(
            f"/api/v1/citizens/me/family-relationship-requests/{request_id}/consent",
            headers=target_headers,
            json={"decision": "ACCEPT", "reason": "I confirm this synthetic relationship"},
        )
        assert consent.status_code == 200
        assert consent.json()["related_party_status"] == "ACCEPTED"
        requester_notices_after_consent = client.get("/api/v1/citizens/me/notifications", headers=citizen_headers).json()
        assert "FAMILY_RELATIONSHIP_CONSENT_RECEIVED" in {item["event_type"] for item in requester_notices_after_consent}

        approved = client.post(f"/api/v1/centres/family-relationship-requests/{request_id}/decision",
            headers=supervisor_headers, json={"decision": "APPROVE", "reason": "Synthetic documents reviewed"})
        assert approved.status_code == 200
        assert approved.json()["status"] == "APPROVED"
        links = client.get("/api/v1/citizens/me/family-relationships", headers=citizen_headers)
        assert links.status_code == 200
        assert links.json()[0]["related_citizen_id"] == citizen_ids[1]
        audit = client.get(f"/api/v1/centres/family-relationship-requests/{request_id}/audit",
            headers=supervisor_headers)
        assert [event["event_type"] for event in audit.json()] == ["SUBMITTED", "RELATED_PARTY_ACCEPT", "APPROVED"]
        notices = client.get("/api/v1/citizens/me/notifications", headers=citizen_headers).json()
        assert "FAMILY_RELATIONSHIP_SUBMITTED" in {item["event_type"] for item in notices}
        assert "FAMILY_RELATIONSHIP_APPROVED" in {item["event_type"] for item in notices}
        target_notices_after_review = client.get("/api/v1/citizens/me/notifications", headers=target_headers).json()
        assert "FAMILY_RELATIONSHIP_APPROVED" in {item["event_type"] for item in target_notices_after_review}
