from datetime import datetime, timezone

from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

from app.database import Base, get_db
from app.citizen_security import require_citizen
from app.family_relationships import router
from app.models import Citizen, FamilyRelationship, FamilyRelationshipRequest


def _citizen(citizen_id: str, name: str) -> Citizen:
    return Citizen(
        citizen_id=citizen_id, cnic=f"00000-{sum(ord(char) for char in citizen_id) % 10000000:07d}-0",
        full_name=name, date_of_birth="1990-01-01", gender="UNSPECIFIED",
        province="Sindh", district="Karachi", tehsil="Karachi",
        present_address="Synthetic address", permanent_address="Synthetic address",
        identity_status="ACTIVE", family_id="FAM-SYN-1",
        data_classification="SYNTHETIC", is_seeded=False,
    )


def test_family_tree_returns_only_approved_synthetic_links_and_respects_depth():
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    with Session(engine) as db:
        people = [
            _citizen("CIT-ROOT", "Root Citizen"),
            _citizen("CIT-PARENT", "Parent Citizen"),
            _citizen("CIT-GRAND", "Grandparent Citizen"),
            _citizen("CIT-UNLINKED", "Unlinked Citizen"),
        ]
        db.add_all(people)
        now = datetime.now(timezone.utc)
        requests = [
            FamilyRelationshipRequest(
                request_id="REQ-1", requester_citizen_id="CIT-ROOT",
                related_citizen_id="CIT-PARENT", relationship_type="PARENT",
                status="APPROVED", related_party_status="ACCEPTED",
            ),
            FamilyRelationshipRequest(
                request_id="REQ-2", requester_citizen_id="CIT-PARENT",
                related_citizen_id="CIT-GRAND", relationship_type="PARENT",
                status="APPROVED", related_party_status="ACCEPTED",
            ),
        ]
        db.add_all(requests)
        db.flush()
        db.add_all([
            FamilyRelationship(
                relationship_id="LINK-1", requester_citizen_id="CIT-ROOT",
                related_citizen_id="CIT-PARENT", relationship_type="PARENT",
                approved_request_id="REQ-1", created_at=now,
            ),
            FamilyRelationship(
                relationship_id="LINK-2", requester_citizen_id="CIT-PARENT",
                related_citizen_id="CIT-GRAND", relationship_type="PARENT",
                approved_request_id="REQ-2", created_at=now,
            ),
        ])
        db.commit()

    def override_db():
        with Session(engine) as session:
            yield session

    app = FastAPI()
    app.include_router(router)
    app.dependency_overrides[get_db] = override_db
    app.dependency_overrides[require_citizen] = lambda: "CIT-ROOT"

    with TestClient(app) as client:
        response = client.get("/api/v1/citizens/me/family-tree?depth=1")
        assert response.status_code == 200
        data = response.json()
        assert {person["citizen_id"] for person in data["nodes"]} == {"CIT-ROOT", "CIT-PARENT"}
        assert len(data["edges"]) == 1
        assert data["source"] == "APPROVED_SYNTHETIC_RELATIONSHIPS"
        assert data["authoritative_nadra_data"] is False

        deeper = client.get("/api/v1/citizens/me/family-tree?depth=2")
        assert deeper.status_code == 200
        assert {person["citizen_id"] for person in deeper.json()["nodes"]} == {
            "CIT-ROOT", "CIT-PARENT", "CIT-GRAND"
        }

        invalid = client.get("/api/v1/citizens/me/family-tree?depth=6")
        assert invalid.status_code == 422

    Base.metadata.drop_all(engine)
    engine.dispose()
