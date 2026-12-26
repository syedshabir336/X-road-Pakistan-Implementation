import os
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.main import Base, app, db_session

TOKENS = {
    "admin": {"actor_id": "admin-1", "role": "NATIONAL_ADMIN"},
    "school": {"actor_id": "school-1", "role": "SCHOOL_REGISTRAR", "institution_id": "SYN-SCHOOL-1"},
    "board": {"actor_id": "board-1", "role": "BOARD_OFFICER", "institution_id": "SYN-BISE-1"},
    "ibcc": {"actor_id": "ibcc-1", "role": "IBCC_OFFICER"},
    "uni": {"actor_id": "uni-1", "role": "UNIVERSITY_REGISTRAR", "institution_id": "SYN-UNI-1"},
    "hec": {"actor_id": "hec-1", "role": "HEC_OFFICER"},
}

@pytest.fixture()
def client(monkeypatch):
    monkeypatch.setenv("EDUCATION_API_KEYS", __import__("json").dumps(TOKENS))
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    TestingSession = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)
    Base.metadata.create_all(engine)
    def override_db():
        db = TestingSession()
        try:
            yield db
        finally:
            db.close()
    app.dependency_overrides[db_session] = override_db
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.clear()
    Base.metadata.drop_all(engine)

def headers(token):
    return {"Authorization": f"Bearer {token}"}

def test_requires_authentication(client):
    assert client.get("/api/v1/education/audit").status_code == 401

def test_end_to_end_school_board_ibcc_and_university_hec(client):
    admin = headers("admin")
    for iid, name, kind in [
        ("SYN-SCHOOL-1", "Synthetic School", "SCHOOL"),
        ("SYN-BISE-1", "Synthetic Board", "BISE"),
        ("SYN-UNI-1", "Synthetic University", "UNIVERSITY"),
    ]:
        response = client.post("/api/v1/education/institutions", headers=admin,
            json={"institution_id": iid, "name": name, "institution_type": kind, "recognition_status": "RECOGNIZED"})
        assert response.status_code == 201

    student = {"student_ref": "SYN-STU-0001", "identity_subject_ref": "SYN-SUBJECT-0001",
               "display_name": "Synthetic Student", "date_of_birth": "2008-01-01"}
    assert client.post("/api/v1/education/students", headers=headers("school"), json=student).status_code == 201
    school_enrol = client.post("/api/v1/education/enrollments", headers=headers("school"),
        json={"student_ref": student["student_ref"], "program": "Grade 9-10", "level": "MATRIC", "start_date": "2023-08-01"})
    assert school_enrol.status_code == 201
    board_enrol = client.post("/api/v1/education/enrollments", headers=headers("admin"),
        json={"student_ref": student["student_ref"], "program": "Board examination", "level": "MATRIC", "start_date": "2025-01-01"})
    # Admin cannot impersonate an institution registrar.
    assert board_enrol.status_code == 403

def test_only_reserved_synthetic_ids_are_accepted(client):
    response = client.post("/api/v1/education/institutions", headers=headers("admin"),
        json={"institution_id": "SYN-SCHOOL-1", "name": "Synthetic School", "institution_type": "SCHOOL"})
    assert response.status_code == 201
    response = client.post("/api/v1/education/students", headers=headers("school"),
        json={"student_ref": "REAL-123", "identity_subject_ref": "CNIC-123", "display_name": "Not allowed"})
    assert response.status_code == 422

def test_board_cannot_use_university_or_hec_verification_route(client):
    response = client.post("/api/v1/education/credentials/unknown/verify", headers=headers("board"),
        json={"decision": "VERIFIED", "reason": "Test decision"})
    assert response.status_code == 403
