from datetime import datetime, timezone
import uuid

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from .centre_security import require_centre_staff, require_role
from .citizen_notifications import notify
from .citizen_security import require_citizen
from .database import get_db
from .family_schemas import (FamilyRelationshipConsent, FamilyRelationshipCreate, FamilyRelationshipDecision,
    FamilyRelationshipCorrectionCreate, FamilyRelationshipCorrectionConsent, FamilyRelationshipCorrectionDecision, FamilyMemberHistoryCreate)
from .models import (
    Citizen, EnrolmentApplication, FamilyRelationship,
    FamilyRelationshipAuditEvent, FamilyRelationshipRequest,
    FamilyRelationshipCorrectionRequest, FamilyRelationshipCorrectionAuditEvent,
    FamilyMemberHistoryEvent,
)

router = APIRouter(tags=["family-relationships"])

_INVERSE_RELATIONSHIPS = {
    "PARENT": "CHILD", "CHILD": "PARENT", "SPOUSE": "SPOUSE",
    "SIBLING": "SIBLING", "GUARDIAN": "DEPENDENT",
    "DEPENDENT": "GUARDIAN", "OTHER": "OTHER",
}


def _staff_can_review(db: Session, staff: dict, requester_id: str, related_id: str) -> bool:
    if "NADRA_ADMIN" in staff["roles"]:
        return True
    rows = db.scalars(select(EnrolmentApplication).where(
        EnrolmentApplication.centre_id == staff["centre_id"],
        EnrolmentApplication.citizen_id.in_([requester_id, related_id]),
    )).all()
    return {row.citizen_id for row in rows} == {requester_id, related_id}


def _request_out(row: FamilyRelationshipRequest) -> dict:
    return {
        "request_id": row.request_id,
        "requester_citizen_id": row.requester_citizen_id,
        "related_citizen_id": row.related_citizen_id,
        "relationship_type": row.relationship_type,
        "status": row.status,
        "related_party_status": row.related_party_status,
        "note": row.note,
        "decision_reason": row.decision_reason,
        "created_at": row.created_at,
        "updated_at": row.updated_at,
    }


@router.post("/api/v1/citizens/me/family-relationship-requests", status_code=201)
def submit_relationship_request(
    payload: FamilyRelationshipCreate,
    citizen_id: str = Depends(require_citizen),
    db: Session = Depends(get_db),
):
    if payload.related_citizen_id == citizen_id:
        raise HTTPException(status_code=422, detail="A citizen cannot create a relationship with themselves")
    target = db.get(Citizen, payload.related_citizen_id)
    requester = db.get(Citizen, citizen_id)
    if not target or not requester:
        raise HTTPException(status_code=404, detail="Synthetic citizen record not found")
    if target.data_classification != "SYNTHETIC" or requester.data_classification != "SYNTHETIC":
        raise HTTPException(status_code=403, detail="Only synthetic demonstration records are supported")
    existing_link = db.scalar(select(FamilyRelationship).where(or_(
        (FamilyRelationship.requester_citizen_id == citizen_id) & (FamilyRelationship.related_citizen_id == target.citizen_id),
        (FamilyRelationship.requester_citizen_id == target.citizen_id) & (FamilyRelationship.related_citizen_id == citizen_id),
    )))
    if existing_link:
        raise HTTPException(status_code=409, detail="A relationship between these synthetic records already exists")
    pending = db.scalar(select(FamilyRelationshipRequest).where(
        or_(
            (FamilyRelationshipRequest.requester_citizen_id == citizen_id) & (FamilyRelationshipRequest.related_citizen_id == target.citizen_id),
            (FamilyRelationshipRequest.requester_citizen_id == target.citizen_id) & (FamilyRelationshipRequest.related_citizen_id == citizen_id),
        ),
        FamilyRelationshipRequest.status == "PENDING",
    ))
    if pending:
        raise HTTPException(status_code=409, detail="A matching relationship request is already pending")

    row = FamilyRelationshipRequest(
        request_id=str(uuid.uuid4()),
        requester_citizen_id=citizen_id,
        related_citizen_id=target.citizen_id,
        relationship_type=payload.relationship_type,
        status="PENDING",
        note=payload.note.strip(),
    )
    db.add(row)
    db.flush()
    db.add(FamilyRelationshipAuditEvent(
        request_id=row.request_id, event_type="SUBMITTED",
        actor_id=citizen_id, details="Citizen submitted a synthetic family relationship request",
    ))
    notify(db, citizen_id, "FAMILY_RELATIONSHIP_SUBMITTED")
    notify(db, target.citizen_id, "FAMILY_RELATIONSHIP_CONSENT_REQUIRED")
    db.commit()
    db.refresh(row)
    return _request_out(row)



@router.post("/api/v1/citizens/me/family-relationship-requests/{request_id}/consent")
def respond_to_relationship_request(
    request_id: str,
    payload: FamilyRelationshipConsent,
    citizen_id: str = Depends(require_citizen),
    db: Session = Depends(get_db),
):
    row = db.get(FamilyRelationshipRequest, request_id)
    if not row or row.related_citizen_id != citizen_id:
        raise HTTPException(status_code=404, detail="Family relationship request not found")
    if row.status != "PENDING" or row.related_party_status != "PENDING":
        raise HTTPException(status_code=409, detail="This relationship request can no longer receive a response")
    now = datetime.now(timezone.utc)
    row.related_party_status = "ACCEPTED" if payload.decision == "ACCEPT" else "DECLINED"
    row.related_party_responded_at = now
    if payload.decision == "DECLINE":
        row.status = "REJECTED"
        row.decision_reason = payload.reason.strip() or "Related citizen declined the request"
        row.updated_at = now
    db.add(FamilyRelationshipAuditEvent(
        request_id=row.request_id,
        event_type="RELATED_PARTY_" + payload.decision,
        actor_id=citizen_id,
        details=payload.reason.strip(),
    ))
    if payload.decision == "DECLINE":
        notify(db, row.requester_citizen_id, "FAMILY_RELATIONSHIP_REJECTED")
    else:
        notify(db, row.requester_citizen_id, "FAMILY_RELATIONSHIP_CONSENT_RECEIVED")
    db.commit()
    db.refresh(row)
    return _request_out(row)




@router.get("/api/v1/citizens/me/family-relationship-requests")
def list_my_relationship_requests(
    citizen_id: str = Depends(require_citizen),
    db: Session = Depends(get_db),
):
    rows = db.scalars(select(FamilyRelationshipRequest).where(or_(
        FamilyRelationshipRequest.requester_citizen_id == citizen_id,
        FamilyRelationshipRequest.related_citizen_id == citizen_id,
    )).order_by(FamilyRelationshipRequest.created_at.desc()).limit(100)).all()
    return [_request_out(row) for row in rows]


@router.get("/api/v1/citizens/me/family-relationships")
def list_my_relationships(
    citizen_id: str = Depends(require_citizen),
    db: Session = Depends(get_db),
):
    rows = db.scalars(select(FamilyRelationship).where(or_(
        FamilyRelationship.requester_citizen_id == citizen_id,
        FamilyRelationship.related_citizen_id == citizen_id,
    )).order_by(FamilyRelationship.created_at.desc())).all()
    return [{
        "relationship_id": row.relationship_id,
        "related_citizen_id": row.related_citizen_id if row.requester_citizen_id == citizen_id else row.requester_citizen_id,
        "relationship_type": row.relationship_type if row.requester_citizen_id == citizen_id else _INVERSE_RELATIONSHIPS[row.relationship_type],
        "created_at": row.created_at,
    } for row in rows]


@router.get("/api/v1/centres/family-relationship-requests")
def list_centre_relationship_requests(
    status: str = Query(default="PENDING", pattern="^(PENDING|APPROVED|REJECTED)$"),
    limit: int = Query(default=50, ge=1, le=100),
    staff: dict = Depends(require_centre_staff),
    db: Session = Depends(get_db),
):
    require_role(staff, "CENTRE_SUPERVISOR", "NADRA_ADMIN")
    rows = db.scalars(select(FamilyRelationshipRequest).where(
        FamilyRelationshipRequest.status == status,
    ).order_by(FamilyRelationshipRequest.created_at.asc()).limit(limit)).all()
    return [_request_out(row) for row in rows if _staff_can_review(
        db, staff, row.requester_citizen_id, row.related_citizen_id,
    )]


@router.post("/api/v1/centres/family-relationship-requests/{request_id}/decision")
def decide_relationship_request(
    request_id: str,
    payload: FamilyRelationshipDecision,
    staff: dict = Depends(require_centre_staff),
    db: Session = Depends(get_db),
):
    require_role(staff, "CENTRE_SUPERVISOR", "NADRA_ADMIN")
    row = db.get(FamilyRelationshipRequest, request_id)
    if not row or not _staff_can_review(db, staff, row.requester_citizen_id, row.related_citizen_id):
        raise HTTPException(status_code=404, detail="Family relationship request not found")
    if row.status != "PENDING":
        raise HTTPException(status_code=409, detail="Only pending family relationship requests can be decided")

    now = datetime.now(timezone.utc)
    row.reviewed_by = staff["staff_id"]
    row.decision_reason = payload.reason.strip()
    row.updated_at = now
    if payload.decision == "APPROVE":
        if row.related_party_status != "ACCEPTED":
            raise HTTPException(status_code=409, detail="The related citizen must consent before supervisor approval")
        duplicate = db.scalar(select(FamilyRelationship).where(or_(
            (FamilyRelationship.requester_citizen_id == row.requester_citizen_id) & (FamilyRelationship.related_citizen_id == row.related_citizen_id),
            (FamilyRelationship.requester_citizen_id == row.related_citizen_id) & (FamilyRelationship.related_citizen_id == row.requester_citizen_id),
        )))
        if duplicate:
            raise HTTPException(status_code=409, detail="A relationship between these records already exists")
        row.status = "APPROVED"
        db.add(FamilyRelationship(
            relationship_id=str(uuid.uuid4()),
            requester_citizen_id=row.requester_citizen_id,
            related_citizen_id=row.related_citizen_id,
            relationship_type=row.relationship_type,
            approved_request_id=row.request_id,
        ))
        event_type = "APPROVED"
        notice_type = "FAMILY_RELATIONSHIP_APPROVED"
    else:
        row.status = "REJECTED"
        event_type = "REJECTED"
        notice_type = "FAMILY_RELATIONSHIP_REJECTED"

    db.add(FamilyRelationshipAuditEvent(
        request_id=row.request_id, event_type=event_type,
        actor_id=staff["staff_id"], details=payload.reason.strip(),
    ))
    notify(db, row.requester_citizen_id, notice_type)
    notify(db, row.related_citizen_id, notice_type)
    db.commit()
    db.refresh(row)
    return _request_out(row)


@router.get("/api/v1/centres/family-relationship-requests/{request_id}/audit")
def relationship_request_audit(
    request_id: str,
    staff: dict = Depends(require_centre_staff),
    db: Session = Depends(get_db),
):
    require_role(staff, "CENTRE_SUPERVISOR", "NADRA_ADMIN")
    row = db.get(FamilyRelationshipRequest, request_id)
    if not row or not _staff_can_review(db, staff, row.requester_citizen_id, row.related_citizen_id):
        raise HTTPException(status_code=404, detail="Family relationship request not found")
    events = db.scalars(select(FamilyRelationshipAuditEvent).where(
        FamilyRelationshipAuditEvent.request_id == request_id,
    ).order_by(FamilyRelationshipAuditEvent.event_id)).all()
    return [{
        "event_id": event.event_id,
        "event_type": event.event_type,
        "actor_id": event.actor_id,
        "details": event.details,
        "occurred_at": event.occurred_at,
    } for event in events]


@router.get("/api/v1/citizens/me/family-tree")
def get_my_family_tree(
    depth: int = Query(default=3, ge=1, le=5),
    citizen_id: str = Depends(require_citizen),
    db: Session = Depends(get_db),
):
    """Return a bounded, consent-approved synthetic family graph for the signed-in citizen."""
    root = db.get(Citizen, citizen_id)
    if not root:
        raise HTTPException(status_code=404, detail="Synthetic citizen record not found")

    nodes = {}
    edges = {}
    frontier = [(citizen_id, 0)]
    visited = {citizen_id}
    while frontier and len(nodes) < 100:
        current_id, level = frontier.pop(0)
        person = db.get(Citizen, current_id)
        if not person or person.data_classification != "SYNTHETIC":
            continue
        nodes[current_id] = {
            "citizen_id": person.citizen_id,
            "full_name": person.full_name,
            "date_of_birth": person.date_of_birth,
            "gender": person.gender,
            "identity_status": person.identity_status,
            "data_classification": "SYNTHETIC",
            "generation": level,
        }
        if level >= depth:
            continue
        links = db.scalars(select(FamilyRelationship).where(or_(
            FamilyRelationship.requester_citizen_id == current_id,
            FamilyRelationship.related_citizen_id == current_id,
        ))).all()
        for link in links:
            other_id = link.related_citizen_id if link.requester_citizen_id == current_id else link.requester_citizen_id
            other = db.get(Citizen, other_id)
            if not other or other.data_classification != "SYNTHETIC":
                continue
            source, target = sorted((link.requester_citizen_id, link.related_citizen_id))
            edge_key = link.relationship_id
            relationship = link.relationship_type if link.requester_citizen_id == current_id else _INVERSE_RELATIONSHIPS[link.relationship_type]
            edges[edge_key] = {
                "relationship_id": link.relationship_id,
                "source": source,
                "target": target,
                "relationship_type": relationship,
                "created_at": link.created_at,
                "data_classification": "SYNTHETIC",
            }
            if other_id not in visited and len(visited) < 100:
                visited.add(other_id)
                frontier.append((other_id, level + 1))

    history_rows = db.scalars(select(FamilyMemberHistoryEvent).where(
        FamilyMemberHistoryEvent.citizen_id.in_(list(nodes.keys())),
    ).order_by(FamilyMemberHistoryEvent.effective_date.desc())).all() if nodes else []
    history_by_citizen = {}
    for event in history_rows:
        history_by_citizen.setdefault(event.citizen_id, []).append({
            "event_type": event.event_type,
            "effective_date": event.effective_date,
            "note": event.note,
            "data_classification": "SYNTHETIC",
        })
    for node_id, node in nodes.items():
        node["history_events"] = history_by_citizen.get(node_id, [])

    return {
        "root_citizen_id": citizen_id,
        "depth": depth,
        "nodes": list(nodes.values()),
        "edges": list(edges.values()),
        "data_classification": "SYNTHETIC",
        "source": "APPROVED_SYNTHETIC_RELATIONSHIPS",
        "authoritative_nadra_data": False,
    }


def _correction_out(row: FamilyRelationshipCorrectionRequest, viewer_id: str | None = None) -> dict:
    reverse_view = viewer_id == row.other_citizen_id
    current_type = _INVERSE_RELATIONSHIPS[row.current_relationship_type] if reverse_view else row.current_relationship_type
    proposed_type = _INVERSE_RELATIONSHIPS[row.proposed_relationship_type] if reverse_view else row.proposed_relationship_type
    return {
        "correction_id": row.correction_id,
        "relationship_id": row.relationship_id,
        "requester_citizen_id": row.requester_citizen_id,
        "other_citizen_id": row.other_citizen_id,
        "current_relationship_type": current_type,
        "proposed_relationship_type": proposed_type,
        "requester_reason": row.requester_reason,
        "other_party_status": row.other_party_status,
        "other_party_reason": row.other_party_reason,
        "status": row.status,
        "decision_reason": row.decision_reason,
        "created_at": row.created_at,
        "updated_at": row.updated_at,
    }


@router.get("/api/v1/citizens/me/family-corrections")
def list_my_family_corrections(
    citizen_id: str = Depends(require_citizen),
    db: Session = Depends(get_db),
):
    rows = db.scalars(select(FamilyRelationshipCorrectionRequest).where(or_(
        FamilyRelationshipCorrectionRequest.requester_citizen_id == citizen_id,
        FamilyRelationshipCorrectionRequest.other_citizen_id == citizen_id,
    )).order_by(FamilyRelationshipCorrectionRequest.created_at.desc()).limit(100)).all()
    return [_correction_out(row, citizen_id) for row in rows]


@router.post("/api/v1/citizens/me/family-relationships/{relationship_id}/corrections", status_code=201)
def submit_family_correction(
    relationship_id: str,
    payload: FamilyRelationshipCorrectionCreate,
    citizen_id: str = Depends(require_citizen),
    db: Session = Depends(get_db),
):
    link = db.get(FamilyRelationship, relationship_id)
    if not link or citizen_id not in (link.requester_citizen_id, link.related_citizen_id):
        raise HTTPException(status_code=404, detail="Approved family relationship not found")
    first = db.get(Citizen, link.requester_citizen_id)
    second = db.get(Citizen, link.related_citizen_id)
    if not first or not second or first.data_classification != "SYNTHETIC" or second.data_classification != "SYNTHETIC":
        raise HTTPException(status_code=403, detail="Corrections are limited to synthetic demonstration relationships")
    current_for_citizen = link.relationship_type if citizen_id == link.requester_citizen_id else _INVERSE_RELATIONSHIPS[link.relationship_type]
    if payload.proposed_relationship_type == current_for_citizen:
        raise HTTPException(status_code=422, detail="Proposed relationship type is unchanged")
    canonical_proposed_type = payload.proposed_relationship_type if citizen_id == link.requester_citizen_id else _INVERSE_RELATIONSHIPS[payload.proposed_relationship_type]
    pending = db.scalar(select(FamilyRelationshipCorrectionRequest).where(
        FamilyRelationshipCorrectionRequest.relationship_id == relationship_id,
        FamilyRelationshipCorrectionRequest.status == "PENDING",
    ))
    if pending:
        raise HTTPException(status_code=409, detail="A correction request is already pending for this relationship")
    other_id = link.related_citizen_id if citizen_id == link.requester_citizen_id else link.requester_citizen_id
    row = FamilyRelationshipCorrectionRequest(
        correction_id=str(uuid.uuid4()), relationship_id=relationship_id,
        requester_citizen_id=citizen_id, other_citizen_id=other_id,
        current_relationship_type=link.relationship_type,
        proposed_relationship_type=canonical_proposed_type,
        requester_reason=payload.reason.strip(),
    )
    db.add(row)
    db.flush()
    db.add(FamilyRelationshipCorrectionAuditEvent(
        correction_id=row.correction_id, event_type="SUBMITTED",
        actor_id=citizen_id, details=payload.reason.strip(),
    ))
    notify(db, other_id, "FAMILY_RELATIONSHIP_CORRECTION_CONSENT_REQUIRED")
    db.commit()
    db.refresh(row)
    return _correction_out(row, citizen_id)


@router.post("/api/v1/citizens/me/family-corrections/{correction_id}/consent")
def respond_to_family_correction(
    correction_id: str,
    payload: FamilyRelationshipCorrectionConsent,
    citizen_id: str = Depends(require_citizen),
    db: Session = Depends(get_db),
):
    row = db.get(FamilyRelationshipCorrectionRequest, correction_id)
    if not row or row.other_citizen_id != citizen_id:
        raise HTTPException(status_code=404, detail="Family correction request not found")
    if row.status != "PENDING" or row.other_party_status != "PENDING":
        raise HTTPException(status_code=409, detail="This correction request can no longer receive a response")
    row.other_party_status = "ACCEPTED" if payload.decision == "ACCEPT" else "DECLINED"
    row.other_party_reason = payload.reason.strip()
    row.updated_at = datetime.now(timezone.utc)
    if payload.decision == "DECLINE":
        row.status = "REJECTED"
        row.decision_reason = "Other citizen declined the proposed correction"
    db.add(FamilyRelationshipCorrectionAuditEvent(
        correction_id=row.correction_id, event_type="OTHER_PARTY_" + payload.decision,
        actor_id=citizen_id, details=payload.reason.strip(),
    ))
    notify(db, row.requester_citizen_id, "FAMILY_RELATIONSHIP_CORRECTION_" + payload.decision)
    db.commit()
    db.refresh(row)
    return _correction_out(row, citizen_id)


@router.get("/api/v1/centres/family-corrections")
def list_centre_family_corrections(
    status: str = Query(default="PENDING", pattern="^(PENDING|APPROVED|REJECTED)$"),
    limit: int = Query(default=50, ge=1, le=100),
    staff: dict = Depends(require_centre_staff),
    db: Session = Depends(get_db),
):
    require_role(staff, "CENTRE_SUPERVISOR", "NADRA_ADMIN")
    rows = db.scalars(select(FamilyRelationshipCorrectionRequest).where(
        FamilyRelationshipCorrectionRequest.status == status,
    ).order_by(FamilyRelationshipCorrectionRequest.created_at.asc()).limit(limit)).all()
    output = []
    for row in rows:
        if _staff_can_review(db, staff, row.requester_citizen_id, row.other_citizen_id):
            output.append(_correction_out(row))
    return output


@router.post("/api/v1/centres/family-corrections/{correction_id}/decision")
def decide_family_correction(
    correction_id: str,
    payload: FamilyRelationshipCorrectionDecision,
    staff: dict = Depends(require_centre_staff),
    db: Session = Depends(get_db),
):
    require_role(staff, "CENTRE_SUPERVISOR", "NADRA_ADMIN")
    row = db.get(FamilyRelationshipCorrectionRequest, correction_id)
    if not row or not _staff_can_review(db, staff, row.requester_citizen_id, row.other_citizen_id):
        raise HTTPException(status_code=404, detail="Family correction request not found")
    if row.status != "PENDING":
        raise HTTPException(status_code=409, detail="Only pending correction requests can be decided")
    if payload.decision == "APPROVE":
        if row.other_party_status != "ACCEPTED":
            raise HTTPException(status_code=409, detail="The other citizen must consent before correction approval")
        link = db.get(FamilyRelationship, row.relationship_id)
        if not link:
            raise HTTPException(status_code=409, detail="The approved relationship no longer exists")
        if link.relationship_type != row.current_relationship_type:
            raise HTTPException(status_code=409, detail="The relationship changed after this correction was submitted")
        link.relationship_type = row.proposed_relationship_type
        event_type = "APPROVED"
    else:
        event_type = "REJECTED"
    row.status = event_type
    row.reviewed_by = staff["staff_id"]
    row.decision_reason = payload.reason.strip()
    row.updated_at = datetime.now(timezone.utc)
    db.add(FamilyRelationshipCorrectionAuditEvent(
        correction_id=row.correction_id, event_type=event_type,
        actor_id=staff["staff_id"], details=payload.reason.strip(),
    ))
    notify(db, row.requester_citizen_id, "FAMILY_RELATIONSHIP_CORRECTION_" + event_type)
    notify(db, row.other_citizen_id, "FAMILY_RELATIONSHIP_CORRECTION_" + event_type)
    db.commit()
    db.refresh(row)
    return _correction_out(row)


@router.get("/api/v1/centres/family-corrections/{correction_id}/audit")
def family_correction_audit(
    correction_id: str,
    staff: dict = Depends(require_centre_staff),
    db: Session = Depends(get_db),
):
    require_role(staff, "CENTRE_SUPERVISOR", "NADRA_ADMIN")
    row = db.get(FamilyRelationshipCorrectionRequest, correction_id)
    if not row or not _staff_can_review(db, staff, row.requester_citizen_id, row.other_citizen_id):
        raise HTTPException(status_code=404, detail="Family correction request not found")
    events = db.scalars(select(FamilyRelationshipCorrectionAuditEvent).where(
        FamilyRelationshipCorrectionAuditEvent.correction_id == correction_id,
    ).order_by(FamilyRelationshipCorrectionAuditEvent.event_id)).all()
    return [{
        "event_id": event.event_id, "event_type": event.event_type,
        "actor_id": event.actor_id, "details": event.details,
        "occurred_at": event.occurred_at,
    } for event in events]


@router.get("/api/v1/citizens/{citizen_id}/family-history-events")
def list_family_history_events(
    citizen_id: str,
    staff: dict = Depends(require_centre_staff),
    db: Session = Depends(get_db),
):
    require_role(staff, "NADRA_ADMIN")
    citizen = db.get(Citizen, citizen_id)
    if not citizen or citizen.data_classification != "SYNTHETIC":
        raise HTTPException(status_code=404, detail="Synthetic citizen record not found")
    rows = db.scalars(select(FamilyMemberHistoryEvent).where(
        FamilyMemberHistoryEvent.citizen_id == citizen_id,
    ).order_by(FamilyMemberHistoryEvent.effective_date.desc())).all()
    return [{
        "event_id": row.event_id, "citizen_id": row.citizen_id,
        "event_type": row.event_type, "effective_date": row.effective_date,
        "note": row.note, "recorded_by": row.recorded_by,
        "data_classification": row.data_classification, "created_at": row.created_at,
    } for row in rows]


@router.post("/api/v1/citizens/{citizen_id}/family-history-events", status_code=201)
def record_family_history_event(
    citizen_id: str,
    payload: FamilyMemberHistoryCreate,
    staff: dict = Depends(require_centre_staff),
    db: Session = Depends(get_db),
):
    require_role(staff, "NADRA_ADMIN")
    citizen = db.get(Citizen, citizen_id)
    if not citizen or citizen.data_classification != "SYNTHETIC":
        raise HTTPException(status_code=404, detail="Synthetic citizen record not found")
    row = FamilyMemberHistoryEvent(
        event_id=str(uuid.uuid4()), citizen_id=citizen_id,
        event_type=payload.event_type, effective_date=payload.effective_date,
        note=payload.note.strip(), recorded_by=staff["staff_id"],
        data_classification="SYNTHETIC",
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    return {
        "event_id": row.event_id, "citizen_id": row.citizen_id,
        "event_type": row.event_type, "effective_date": row.effective_date,
        "note": row.note, "recorded_by": row.recorded_by,
        "data_classification": row.data_classification, "created_at": row.created_at,
    }
