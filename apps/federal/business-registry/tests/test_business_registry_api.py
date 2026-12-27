import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool
from app import business_registry_main as registry
from app.business_registry_models import BusinessRegistryBase, BusinessRegistryEvent

@pytest.fixture()
def client(monkeypatch):
    engine=create_engine("sqlite://",connect_args={"check_same_thread":False},poolclass=StaticPool)
    testing_session=sessionmaker(bind=engine,autoflush=False,autocommit=False)
    BusinessRegistryBase.metadata.create_all(engine)
    monkeypatch.setattr(registry,"SessionLocal",testing_session)
    monkeypatch.setattr(registry,"engine",engine)
    monkeypatch.setenv("BUSINESS_REGISTRY_ADMIN_KEY","test-registrar-key")
    # Existing workflow tests exercise the explicitly opted-in synthetic-only local mode.
    monkeypatch.setenv("BUSINESS_REGISTRY_ALLOW_UNAUTHENTICATED_DEMO","true")
    with TestClient(registry.app) as test_client: yield test_client
    BusinessRegistryBase.metadata.drop_all(engine)

def payload(entity_type="PRIVATE_LIMITED",province=None,owners=None):
    return {"name":"Example Pakistan Technologies","entity_type":entity_type,"jurisdiction_province":province,
      "registered_address":"Plot 1, Shahrah-e-Faisal, Karachi","district":"Karachi","business_activity":"Software services",
      "email":"registry@example.test","applicant_reference":"SYNTHETIC-APPLICANT-001",
      "owners":owners or [{"full_name":"Demo Founder","identity_reference":"SYNTHETIC-ID-001","role":"DIRECTOR","ownership_percent":100,"is_beneficial_owner":True}]}


def test_applicant_writes_fail_closed_without_oidc_or_explicit_demo_opt_in(client,monkeypatch):
    monkeypatch.delenv("BUSINESS_REGISTRY_ALLOW_UNAUTHENTICATED_DEMO",raising=False)
    response=client.post("/api/v1/business-registry/businesses",json=payload())
    assert response.status_code==503
    assert "Applicant authentication is disabled" in response.json()["detail"]

def test_oidc_applicant_identity_is_server_bound_and_records_are_owner_scoped(client,monkeypatch):
    monkeypatch.setattr(registry,"OIDC_REQUIRED",True)
    def fake_verified_oidc(authorization):
        if authorization=="Bearer applicant-one":
            return {"sub":"applicant-001","roles":["CITIZEN"]}
        if authorization=="Bearer applicant-two":
            return {"sub":"applicant-002","roles":["CITIZEN"]}
        if authorization=="Bearer registrar":
            return {"sub":"registrar-001","roles":["REGISTRAR"],"authority":"FEDERAL_SECP"}
        raise registry.HTTPException(status_code=401,detail="Invalid test token.")
    monkeypatch.setattr(registry,"verified_oidc",fake_verified_oidc)
    monkeypatch.setenv("BUSINESS_REGISTRY_ALLOW_UNAUTHENTICATED_DEMO","true")
    forged=payload()
    forged["applicant_reference"]="SPOOFED-APPLICANT"
    created=client.post("/api/v1/business-registry/businesses",headers={"Authorization":"Bearer applicant-one"},json=forged)
    assert created.status_code==201
    business=created.json()
    assert business["applicant_reference"]=="applicant-001"
    business_id=business["business_id"]
    with registry.SessionLocal() as db:
        event=db.query(BusinessRegistryEvent).filter_by(business_id=business_id,event_type="NAME_RESERVED").one()
        assert event.actor=="applicant-001"

    # A second authenticated citizen cannot submit or mutate another applicant's record.
    denied=client.post(f"/api/v1/business-registry/businesses/{business_id}/submit",headers={"Authorization":"Bearer applicant-two"})
    assert denied.status_code==404
    submitted=client.post(f"/api/v1/business-registry/businesses/{business_id}/submit",headers={"Authorization":"Bearer applicant-one"})
    assert submitted.status_code==200
    assert submitted.json()["status"]=="SUBMITTED"
    registrar_headers={"Authorization":"Bearer registrar"}
    reviewed=client.post(f"/api/v1/business-registry/businesses/{business_id}/workflow",headers=registrar_headers,json={"action":"UNDER_REVIEW"})
    assert reviewed.status_code==200
    active=client.post(f"/api/v1/business-registry/businesses/{business_id}/workflow",headers=registrar_headers,json={"action":"ACTIVE"})
    assert active.status_code==200

    filing_payload={"filing_type":"ANNUAL_RETURN","reporting_period":"2026","details":{"synthetic":True},"submitted_by":"SPOOFED-SUBMITTER"}
    own_filing=client.post(f"/api/v1/business-registry/businesses/{business_id}/filings",headers={"Authorization":"Bearer applicant-one"},json=filing_payload)
    assert own_filing.status_code==201
    assert own_filing.json()["submitted_by"]=="applicant-001"
    with registry.SessionLocal() as db:
        event=db.query(BusinessRegistryEvent).filter_by(business_id=business_id,event_type="STATUTORY_FILING_SUBMITTED").one()
        assert event.actor=="applicant-001"
    other_filing=client.post(f"/api/v1/business-registry/businesses/{business_id}/filings",headers={"Authorization":"Bearer applicant-two"},json=filing_payload)
    assert other_filing.status_code==404

    change_payload={"owners":[{"full_name":"Demo Founder","identity_reference":"SYNTHETIC-ID-001","role":"DIRECTOR","ownership_percent":100,"is_beneficial_owner":True}],"reason":"Synthetic applicant ownership update","submitted_by":"SPOOFED-SUBMITTER"}
    own_change=client.post(f"/api/v1/business-registry/businesses/{business_id}/ownership-changes",headers={"Authorization":"Bearer applicant-one"},json=change_payload)
    assert own_change.status_code==201
    assert own_change.json()["submitted_by"]=="applicant-001"
    with registry.SessionLocal() as db:
        event=db.query(BusinessRegistryEvent).filter_by(business_id=business_id,event_type="OWNERSHIP_CHANGE_SUBMITTED").one()
        assert event.actor=="applicant-001"
    other_change=client.post(f"/api/v1/business-registry/businesses/{business_id}/ownership-changes",headers={"Authorization":"Bearer applicant-two"},json=change_payload)
    assert other_change.status_code==404

def test_oidc_business_applicant_role_is_required(client,monkeypatch):
    monkeypatch.setattr(registry,"OIDC_REQUIRED",True)
    monkeypatch.setattr(registry,"verified_oidc",lambda authorization:{"sub":"staff-001","roles":["AUDITOR"],"authority":"FEDERAL_SECP"})
    response=client.post("/api/v1/business-registry/businesses",headers={"Authorization":"Bearer auditor"},json=payload())
    assert response.status_code==403

def test_name_reservation_submission_and_approval(client):
    created=client.post("/api/v1/business-registry/businesses",json=payload())
    assert created.status_code==201
    body=created.json()
    assert body["status"]=="NAME_RESERVED" and body["registering_authority"]=="FEDERAL_SECP"
    submitted=client.post(f"/api/v1/business-registry/businesses/{body['business_id']}/submit")
    assert submitted.status_code==200 and submitted.json()["status"]=="SUBMITTED"
    denied=client.post(f"/api/v1/business-registry/businesses/{body['business_id']}/workflow",json={"action":"UNDER_REVIEW"})
    assert denied.status_code==401
    headers={"X-Registry-Admin-Key":"test-registrar-key"}
    reviewed=client.post(f"/api/v1/business-registry/businesses/{body['business_id']}/workflow",headers=headers,json={"action":"UNDER_REVIEW"})
    assert reviewed.status_code==200
    approved=client.post(f"/api/v1/business-registry/businesses/{body['business_id']}/workflow",headers=headers,json={"action":"ACTIVE"})
    assert approved.status_code==200
    number=approved.json()["registration_number"]
    verified=client.get(f"/api/v1/business-registry/verify/{number}")
    assert verified.status_code==200 and verified.json()["status"]=="ACTIVE"
    assert "email" not in verified.json()

def test_provincial_partnership_requires_province_and_two_partners(client):
    assert client.post("/api/v1/business-registry/businesses",json=payload("PARTNERSHIP_FIRM")).status_code==422
    owners=[{"full_name":"Partner One","identity_reference":"SYN-1","role":"PARTNER"},{"full_name":"Partner Two","identity_reference":"SYN-2","role":"PARTNER"}]
    response=client.post("/api/v1/business-registry/businesses",json=payload("PARTNERSHIP_FIRM","SINDH",owners))
    assert response.status_code==201 and response.json()["registering_authority"]=="PROVINCIAL_REGISTRAR"

def test_duplicate_name_is_case_and_whitespace_insensitive(client):
    assert client.post("/api/v1/business-registry/businesses",json=payload()).status_code==201
    duplicate=payload(); duplicate["name"]="  EXAMPLE   PAKISTAN TECHNOLOGIES "
    assert client.post("/api/v1/business-registry/businesses",json=duplicate).status_code==409

def test_invalid_workflow_transition_is_rejected(client):
    created=client.post("/api/v1/business-registry/businesses",json=payload()).json()
    response=client.post(f"/api/v1/business-registry/businesses/{created['business_id']}/workflow",
      headers={"X-Registry-Admin-Key":"test-registrar-key"},json={"action":"ACTIVE"})
    assert response.status_code==409

def test_statutory_filing_submission_and_registrar_decision(client):
    headers={"X-Registry-Admin-Key":"test-registrar-key"}
    created=client.post("/api/v1/business-registry/businesses",json=payload()).json()
    business_id=created["business_id"]
    client.post(f"/api/v1/business-registry/businesses/{business_id}/submit")
    client.post(f"/api/v1/business-registry/businesses/{business_id}/workflow",headers=headers,json={"action":"UNDER_REVIEW"})
    approved=client.post(f"/api/v1/business-registry/businesses/{business_id}/workflow",headers=headers,json={"action":"ACTIVE"})
    assert approved.status_code==200
    filing=client.post(f"/api/v1/business-registry/businesses/{business_id}/filings",json={
        "filing_type":"ANNUAL_RETURN","reporting_period":"2026",
        "details":{"declared_employees":12,"synthetic":True},"submitted_by":"SYNTHETIC-APPLICANT-001"})
    assert filing.status_code==201
    filing_id=filing.json()["filing_id"]
    assert filing.json()["status"]=="SUBMITTED"
    assert client.get(f"/api/v1/business-registry/businesses/{business_id}/filings").status_code==401
    listed=client.get(f"/api/v1/business-registry/businesses/{business_id}/filings",headers=headers)
    assert listed.status_code==200 and len(listed.json())==1
    decision=client.post(f"/api/v1/business-registry/filings/{filing_id}/decision",headers=headers,
        json={"decision":"ACCEPTED","registrar_note":"Synthetic filing accepted."})
    assert decision.status_code==200 and decision.json()["status"]=="ACCEPTED"
    assert decision.json()["decided_at"] is not None
    duplicate=client.post(f"/api/v1/business-registry/filings/{filing_id}/decision",headers=headers,json={"decision":"REJECTED"})
    assert duplicate.status_code==409

def test_statutory_filings_require_active_business(client):
    created=client.post("/api/v1/business-registry/businesses",json=payload()).json()
    response=client.post(f"/api/v1/business-registry/businesses/{created['business_id']}/filings",json={
        "filing_type":"ANNUAL_RETURN","details":{},"submitted_by":"SYNTHETIC-APPLICANT-001"})
    assert response.status_code==409

def test_ownership_change_requires_registrar_approval_and_preserves_history(client):
    headers={"X-Registry-Admin-Key":"test-registrar-key"}
    created=client.post("/api/v1/business-registry/businesses",json=payload()).json()
    business_id=created["business_id"]
    client.post(f"/api/v1/business-registry/businesses/{business_id}/submit")
    client.post(f"/api/v1/business-registry/businesses/{business_id}/workflow",headers=headers,json={"action":"UNDER_REVIEW"})
    approved=client.post(f"/api/v1/business-registry/businesses/{business_id}/workflow",headers=headers,json={"action":"ACTIVE"})
    assert approved.status_code==200
    proposed=[
        {"full_name":"Founder One","identity_reference":"SYN-OWNER-01","role":"SHAREHOLDER","ownership_percent":60,"is_beneficial_owner":True},
        {"full_name":"Founder Two","identity_reference":"SYN-OWNER-02","role":"SHAREHOLDER","ownership_percent":40,"is_beneficial_owner":True},
    ]
    change=client.post(f"/api/v1/business-registry/businesses/{business_id}/ownership-changes",json={
        "owners":proposed,"authorized_share_capital":1000000,"paid_up_share_capital":500000,
        "reason":"Synthetic transfer and capital update","submitted_by":"SYNTHETIC-APPLICANT-001"})
    assert change.status_code==201 and change.json()["status"]=="SUBMITTED"
    change_id=change.json()["change_id"]
    assert client.get(f"/api/v1/business-registry/businesses/{business_id}").status_code==401
    denied=client.post(f"/api/v1/business-registry/ownership-changes/{change_id}/decision",json={"decision":"ACCEPTED"})
    assert denied.status_code==401
    decision=client.post(f"/api/v1/business-registry/ownership-changes/{change_id}/decision",headers=headers,json={"decision":"ACCEPTED"})
    assert decision.status_code==200 and decision.json()["status"]=="ACCEPTED"
    record=client.get(f"/api/v1/business-registry/businesses/{business_id}",headers=headers)
    assert record.status_code==200
    assert record.json()["authorized_share_capital"]==1000000
    assert record.json()["paid_up_share_capital"]==500000
    assert {o["full_name"] for o in record.json()["owners"]}=={"Founder One","Founder Two"}
    history=client.get(f"/api/v1/business-registry/businesses/{business_id}/ownership-changes",headers=headers)
    assert history.status_code==200 and len(history.json())==1

def test_ownership_change_rejects_share_percentage_and_capital_errors(client):
    headers={"X-Registry-Admin-Key":"test-registrar-key"}
    created=client.post("/api/v1/business-registry/businesses",json=payload()).json()
    business_id=created["business_id"]
    client.post(f"/api/v1/business-registry/businesses/{business_id}/submit")
    client.post(f"/api/v1/business-registry/businesses/{business_id}/workflow",headers=headers,json={"action":"UNDER_REVIEW"})
    client.post(f"/api/v1/business-registry/businesses/{business_id}/workflow",headers=headers,json={"action":"ACTIVE"})
    owners=[
        {"full_name":"Holder One","identity_reference":"SYN-1","role":"SHAREHOLDER","ownership_percent":70},
        {"full_name":"Holder Two","identity_reference":"SYN-2","role":"SHAREHOLDER","ownership_percent":20},
    ]
    invalid=client.post(f"/api/v1/business-registry/businesses/{business_id}/ownership-changes",json={
        "owners":owners,"authorized_share_capital":100,"paid_up_share_capital":150,
        "reason":"Synthetic invalid proposal","submitted_by":"SYNTHETIC-APPLICANT-001"})
    assert invalid.status_code==422

def test_registrar_credentials_are_scoped_by_authority_province_and_role(client,monkeypatch):
    headers={"X-Registry-Admin-Key":"test-registrar-key"}
    owners=[
        {"full_name":"Partner One","identity_reference":"SYN-1","role":"PARTNER","ownership_percent":50},
        {"full_name":"Partner Two","identity_reference":"SYN-2","role":"PARTNER","ownership_percent":50},
    ]
    created=client.post("/api/v1/business-registry/businesses",json=payload("PARTNERSHIP_FIRM","SINDH",owners)).json()
    business_id=created["business_id"]
    client.post(f"/api/v1/business-registry/businesses/{business_id}/submit")
    client.post(f"/api/v1/business-registry/businesses/{business_id}/workflow",headers=headers,json={"action":"UNDER_REVIEW"})
    client.post(f"/api/v1/business-registry/businesses/{business_id}/workflow",headers=headers,json={"action":"ACTIVE"})
    credentials=[
        {"api_key":"sindh-registrar-secret","registrar_id":"SINDH-REG-01","authority":"PROVINCIAL_REGISTRAR","province":"SINDH","roles":["REGISTRAR"]},
        {"api_key":"punjab-registrar-secret","registrar_id":"PUNJAB-REG-01","authority":"PROVINCIAL_REGISTRAR","province":"PUNJAB","roles":["REGISTRAR"]},
        {"api_key":"auditor-secret","registrar_id":"AUDIT-01","authority":"PROVINCIAL_REGISTRAR","province":"SINDH","roles":["AUDITOR"]},
    ]
    import json
    monkeypatch.setenv("BUSINESS_REGISTRY_REGISTRAR_KEYS",json.dumps(credentials))
    assert client.get(f"/api/v1/business-registry/businesses/{business_id}",headers={"X-Registry-Admin-Key":"sindh-registrar-secret"}).status_code==200
    assert client.get(f"/api/v1/business-registry/businesses/{business_id}",headers={"X-Registry-Admin-Key":"punjab-registrar-secret"}).status_code==403
    auditor={"X-Registry-Admin-Key":"auditor-secret"}
    assert client.get(f"/api/v1/business-registry/businesses/{business_id}",headers=auditor).status_code==200
    denied=client.post(f"/api/v1/business-registry/businesses/{business_id}/workflow",headers=auditor,json={"action":"SUSPENDED"})
    assert denied.status_code==403

def test_managed_registrar_credential_issue_authenticate_and_revoke(client,monkeypatch):
    import json
    monkeypatch.setenv("BUSINESS_REGISTRY_PROVISIONING_KEY","provisioning-secret")
    monkeypatch.setenv("BUSINESS_REGISTRY_CREDENTIAL_PEPPER","test-pepper-value")
    provision={"X-Registry-Provisioning-Key":"provisioning-secret"}
    denied=client.post("/api/v1/business-registry/registrars/credentials",json={
        "registrar_id":"SECP-REG-02","authority":"FEDERAL_SECP","roles":["REGISTRAR"]})
    assert denied.status_code==401
    issued=client.post("/api/v1/business-registry/registrars/credentials",headers=provision,json={
        "registrar_id":"SECP-REG-02","authority":"FEDERAL_SECP","roles":["REGISTRAR"]})
    assert issued.status_code==201
    credential=issued.json()
    raw_key=credential["api_key"]
    assert raw_key and "key_hash" not in credential
    created=client.post("/api/v1/business-registry/businesses",json=payload()).json()
    business_id=created["business_id"]
    assert client.get(f"/api/v1/business-registry/businesses/{business_id}",
        headers={"X-Registry-Admin-Key":raw_key}).status_code==200
    listing=client.get("/api/v1/business-registry/registrars/credentials",headers=provision)
    assert listing.status_code==200 and "key_hash" not in listing.text and raw_key not in listing.text
    revoked=client.post(f"/api/v1/business-registry/registrars/credentials/{credential['credential_id']}/revoke",headers=provision)
    assert revoked.status_code==200 and revoked.json()["revoked_at"] is not None
    assert client.get(f"/api/v1/business-registry/businesses/{business_id}",
        headers={"X-Registry-Admin-Key":raw_key}).status_code==401
    again=client.post(f"/api/v1/business-registry/registrars/credentials/{credential['credential_id']}/revoke",headers=provision)
    assert again.status_code==409

def test_managed_registrar_credential_requires_province_for_provincial_authority(client,monkeypatch):
    monkeypatch.setenv("BUSINESS_REGISTRY_PROVISIONING_KEY","provisioning-secret")
    monkeypatch.setenv("BUSINESS_REGISTRY_CREDENTIAL_PEPPER","test-pepper-value")
    response=client.post("/api/v1/business-registry/registrars/credentials",
        headers={"X-Registry-Provisioning-Key":"provisioning-secret"},
        json={"registrar_id":"PUNJAB-REG-02","authority":"PROVINCIAL_REGISTRAR","roles":["REGISTRAR"]})
    assert response.status_code==422

def test_managed_credentials_authenticate_even_if_legacy_json_is_malformed(client,monkeypatch):
    monkeypatch.setenv("BUSINESS_REGISTRY_PROVISIONING_KEY","provisioning-secret")
    monkeypatch.setenv("BUSINESS_REGISTRY_CREDENTIAL_PEPPER","test-pepper-value")
    issued=client.post("/api/v1/business-registry/registrars/credentials",
        headers={"X-Registry-Provisioning-Key":"provisioning-secret"},
        json={"registrar_id":"SECP-REG-03","authority":"FEDERAL_SECP","roles":["REGISTRAR"]})
    assert issued.status_code==201
    monkeypatch.setenv("BUSINESS_REGISTRY_REGISTRAR_KEYS","{not-valid-json")
    created=client.post("/api/v1/business-registry/businesses",json=payload()).json()
    response=client.get(f"/api/v1/business-registry/businesses/{created['business_id']}",
        headers={"X-Registry-Admin-Key":issued.json()["api_key"]})
    assert response.status_code==200


def test_static_registrar_credentials_reject_invalid_roles_and_scope(client,monkeypatch):
    import json
    monkeypatch.setenv("BUSINESS_REGISTRY_REGISTRAR_KEYS",json.dumps([{
        "api_key":"bad-role-key","registrar_id":"SECP-REG-04","authority":"FEDERAL_SECP",
        "roles":["ROOT"]
    }]))
    bad_role=client.get("/api/v1/business-registry/businesses/nonexistent",
        headers={"X-Registry-Admin-Key":"bad-role-key"})
    assert bad_role.status_code==503
    monkeypatch.setenv("BUSINESS_REGISTRY_REGISTRAR_KEYS",json.dumps([{
        "api_key":"bad-scope-key","registrar_id":"SECP-REG-05","authority":"FEDERAL_SECP",
        "province":"SINDH","roles":["REGISTRAR"]
    }]))
    bad_scope=client.get("/api/v1/business-registry/businesses/nonexistent",
        headers={"X-Registry-Admin-Key":"bad-scope-key"})
    assert bad_scope.status_code==503

def test_individual_provisioner_identity_is_recorded_on_issue_and_revoke(client,monkeypatch):
    import json
    monkeypatch.setenv("BUSINESS_REGISTRY_CREDENTIAL_PEPPER","test-pepper-value")
    monkeypatch.setenv("BUSINESS_REGISTRY_PROVISIONERS",json.dumps([{
        "operator_id":"registry-operator-17","api_key":"operator-secret-17",
        "roles":["CREDENTIAL_ADMIN"]
    }]))
    headers={"X-Registry-Provisioning-Key":"operator-secret-17"}
    issued=client.post("/api/v1/business-registry/registrars/credentials",headers=headers,
        json={"registrar_id":"SECP-REG-17","authority":"FEDERAL_SECP","roles":["REGISTRAR"]})
    assert issued.status_code==201
    credential_id=issued.json()["credential_id"]
    listing=client.get("/api/v1/business-registry/registrars/credentials",headers=headers)
    assert listing.status_code==200
    assert listing.json()[0]["created_by"]=="registry-operator-17"
    revoked=client.post(f"/api/v1/business-registry/registrars/credentials/{credential_id}/revoke",headers=headers)
    assert revoked.status_code==200
    assert revoked.json()["revoked_by"]=="registry-operator-17"


def test_individual_provisioner_without_admin_role_is_denied(client,monkeypatch):
    import json
    monkeypatch.setenv("BUSINESS_REGISTRY_PROVISIONERS",json.dumps([{
        "operator_id":"read-only-operator","api_key":"read-only-secret","roles":["AUDITOR"]
    }]))
    response=client.get("/api/v1/business-registry/registrars/credentials",
        headers={"X-Registry-Provisioning-Key":"read-only-secret"})
    assert response.status_code==403

def test_registrar_credential_rotation_replaces_old_key_atomically(client,monkeypatch):
    monkeypatch.setenv("BUSINESS_REGISTRY_PROVISIONING_KEY","rotation-provisioner-secret")
    monkeypatch.setenv("BUSINESS_REGISTRY_CREDENTIAL_PEPPER","rotation-test-pepper")
    provisioning={"X-Registry-Provisioning-Key":"rotation-provisioner-secret"}
    issued=client.post("/api/v1/business-registry/registrars/credentials",headers=provisioning,
        json={"registrar_id":"SECP-ROTATE-01","authority":"FEDERAL_SECP","roles":["REGISTRAR"]})
    assert issued.status_code==201
    original=issued.json()
    business=client.post("/api/v1/business-registry/businesses",json=payload()).json()
    path=f"/api/v1/business-registry/businesses/{business['business_id']}"
    old_headers={"X-Registry-Admin-Key":original["api_key"]}
    assert client.get(path,headers=old_headers).status_code==200
    rotated=client.post(f"/api/v1/business-registry/registrars/credentials/{original['credential_id']}/rotate",
        headers=provisioning)
    assert rotated.status_code==201
    replacement=rotated.json()
    assert replacement["credential_id"]!=original["credential_id"]
    assert replacement["registrar_id"]==original["registrar_id"]
    assert replacement["authority"]==original["authority"]
    assert replacement["roles"]==original["roles"]
    assert replacement["api_key"]!=original["api_key"]
    assert client.get(path,headers=old_headers).status_code==401
    assert client.get(path,headers={"X-Registry-Admin-Key":replacement["api_key"]}).status_code==200
    listing=client.get("/api/v1/business-registry/registrars/credentials",headers=provisioning).json()
    old_record=next(row for row in listing if row["credential_id"]==original["credential_id"])
    new_record=next(row for row in listing if row["credential_id"]==replacement["credential_id"])
    assert old_record["revoked_at"] is not None
    assert old_record["revoked_by"]=="legacy-shared-provisioner"
    assert new_record["created_by"]=="legacy-shared-provisioner"


def test_revoked_registrar_credential_cannot_be_rotated(client,monkeypatch):
    monkeypatch.setenv("BUSINESS_REGISTRY_PROVISIONING_KEY","rotation-provisioner-secret")
    monkeypatch.setenv("BUSINESS_REGISTRY_CREDENTIAL_PEPPER","rotation-test-pepper")
    headers={"X-Registry-Provisioning-Key":"rotation-provisioner-secret"}
    issued=client.post("/api/v1/business-registry/registrars/credentials",headers=headers,
        json={"registrar_id":"SECP-ROTATE-02","authority":"FEDERAL_SECP","roles":["REGISTRAR"]}).json()
    revoked=client.post(f"/api/v1/business-registry/registrars/credentials/{issued['credential_id']}/revoke",headers=headers)
    assert revoked.status_code==200
    rotated=client.post(f"/api/v1/business-registry/registrars/credentials/{issued['credential_id']}/rotate",headers=headers)
    assert rotated.status_code==409


def test_rotation_writes_immutable_audit_events(client,monkeypatch):
    monkeypatch.setenv("BUSINESS_REGISTRY_PROVISIONING_KEY","audit-provisioner-secret")
    monkeypatch.setenv("BUSINESS_REGISTRY_CREDENTIAL_PEPPER","audit-test-pepper")
    headers={"X-Registry-Provisioning-Key":"audit-provisioner-secret"}
    issued=client.post("/api/v1/business-registry/registrars/credentials",headers=headers,
        json={"registrar_id":"AUDIT-ROTATE-01","authority":"FEDERAL_SECP","roles":["REGISTRAR"]})
    assert issued.status_code==201
    old_id=issued.json()["credential_id"]
    rotated=client.post(f"/api/v1/business-registry/registrars/credentials/{old_id}/rotate",headers=headers)
    assert rotated.status_code==201
    new_id=rotated.json()["credential_id"]
    audit=client.get("/api/v1/business-registry/registrars/credential-audit",headers=headers)
    assert audit.status_code==200
    events=audit.json()
    assert [(e["credential_id"],e["action"]) for e in events].count((old_id,"ISSUED"))==1
    assert (old_id,"ROTATED") in [(e["credential_id"],e["action"]) for e in events]
    assert (new_id,"ISSUED") in [(e["credential_id"],e["action"]) for e in events]
    assert all(e["operator_id"]=="legacy-shared-provisioner" for e in events)


def test_readiness_checks_database_connection(client):
    assert client.get("/health/ready").status_code == 200

    class UnavailableSession:
        def execute(self, statement):
            raise registry.SQLAlchemyError("database unavailable")

    def unavailable_database():
        yield UnavailableSession()

    registry.app.dependency_overrides[registry.get_db] = unavailable_database
    try:
        response = client.get("/health/ready")
        assert response.status_code == 503
        assert response.json()["detail"] == "Business registry database is unavailable."
    finally:
        registry.app.dependency_overrides.pop(registry.get_db, None)


def test_applicant_dashboard_lists_only_owned_businesses_and_paginates(client,monkeypatch):
    monkeypatch.setattr(registry,"OIDC_REQUIRED",True)
    def fake_verified_oidc(authorization):
        subjects={"Bearer applicant-one":"applicant-001","Bearer applicant-two":"applicant-002"}
        if authorization in subjects:
            return {"sub":subjects[authorization],"roles":["CITIZEN"]}
        if authorization=="Bearer registrar":
            return {"sub":"registrar-001","roles":["REGISTRAR"],"authority":"FEDERAL_SECP"}
        raise registry.HTTPException(status_code=401,detail="Invalid test token.")
    monkeypatch.setattr(registry,"verified_oidc",fake_verified_oidc)
    one={"Authorization":"Bearer applicant-one"}
    two={"Authorization":"Bearer applicant-two"}
    first=payload(); first.pop("applicant_reference"); first["name"]="Applicant One Business"
    second=payload(); second.pop("applicant_reference"); second["name"]="Applicant Two Business"
    created_one=client.post("/api/v1/business-registry/businesses",headers=one,json=first)
    created_two=client.post("/api/v1/business-registry/businesses",headers=two,json=second)
    assert created_one.status_code==201 and created_two.status_code==201
    first_id=created_one.json()["business_id"]
    second_id=created_two.json()["business_id"]

    own=client.get("/api/v1/business-registry/my/businesses",headers=one)
    assert own.status_code==200
    assert [item["business_id"] for item in own.json()]==[first_id]
    assert own.json()[0]["applicant_reference"]=="applicant-001"
    assert client.get("/api/v1/business-registry/my/businesses?limit=1&offset=1",headers=one).json()==[]
    assert client.get(f"/api/v1/business-registry/my/businesses/{first_id}",headers=one).status_code==200
    assert client.get(f"/api/v1/business-registry/my/businesses/{second_id}",headers=one).status_code==404
    assert client.get("/api/v1/business-registry/my/businesses").status_code==401

def test_applicant_dashboard_exposes_own_filing_and_ownership_history_only(client,monkeypatch):
    monkeypatch.setattr(registry,"OIDC_REQUIRED",True)
    def fake_verified_oidc(authorization):
        if authorization=="Bearer applicant-one":
            return {"sub":"applicant-001","roles":["BUSINESS_APPLICANT"]}
        if authorization=="Bearer applicant-two":
            return {"sub":"applicant-002","roles":["CITIZEN"]}
        if authorization=="Bearer registrar":
            return {"sub":"registrar-001","roles":["REGISTRAR"],"authority":"FEDERAL_SECP"}
        raise registry.HTTPException(status_code=401,detail="Invalid test token.")
    monkeypatch.setattr(registry,"verified_oidc",fake_verified_oidc)
    applicant={"Authorization":"Bearer applicant-one"}
    created=client.post("/api/v1/business-registry/businesses",headers=applicant,json=payload())
    business_id=created.json()["business_id"]
    assert client.post(f"/api/v1/business-registry/businesses/{business_id}/submit",headers=applicant).status_code==200
    registrar={"Authorization":"Bearer registrar"}
    assert client.post(f"/api/v1/business-registry/businesses/{business_id}/workflow",headers=registrar,json={"action":"UNDER_REVIEW"}).status_code==200
    assert client.post(f"/api/v1/business-registry/businesses/{business_id}/workflow",headers=registrar,json={"action":"ACTIVE"}).status_code==200
    filing=client.post(f"/api/v1/business-registry/businesses/{business_id}/filings",headers=applicant,json={
        "filing_type":"ANNUAL_RETURN","reporting_period":"2026","details":{"synthetic":True}})
    assert filing.status_code==201 and filing.json()["submitted_by"]=="applicant-001"
    change=client.post(f"/api/v1/business-registry/businesses/{business_id}/ownership-changes",headers=applicant,json={
        "owners":[{"full_name":"Founder","identity_reference":"SYN-ID-1","role":"DIRECTOR","ownership_percent":100}],
        "reason":"Synthetic ownership update"})
    assert change.status_code==201 and change.json()["submitted_by"]=="applicant-001"
    filings=client.get(f"/api/v1/business-registry/my/businesses/{business_id}/filings",headers=applicant)
    changes=client.get(f"/api/v1/business-registry/my/businesses/{business_id}/ownership-changes",headers=applicant)
    assert filings.status_code==200 and [x["filing_id"] for x in filings.json()]==[filing.json()["filing_id"]]
    assert changes.status_code==200 and [x["change_id"] for x in changes.json()]==[change.json()["change_id"]]
    other={"Authorization":"Bearer applicant-two"}
    assert client.get(f"/api/v1/business-registry/my/businesses/{business_id}/filings",headers=other).status_code==404
    assert client.get(f"/api/v1/business-registry/my/businesses/{business_id}/ownership-changes",headers=other).status_code==404

def test_applicant_dashboard_is_unavailable_in_anonymous_demo_mode(client):
    response=client.get("/api/v1/business-registry/my/businesses")
    assert response.status_code==503
    assert "authenticated OIDC identity" in response.json()["detail"]
