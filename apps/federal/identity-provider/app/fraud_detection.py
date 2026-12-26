"""Explainable anomaly screening for fictional identity demonstration records.

This module produces investigation leads only. It never changes citizen identity
status, rejects an application, or makes a legal/fraud determination.
"""
from collections import defaultdict
from datetime import date, datetime, timezone
import hashlib
import json
import re
import uuid

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from .centre_security import require_centre_staff, require_role
from .database import get_db
from .models import (
    Citizen, EnrolmentApplication, FamilyRelationship, FamilyMemberHistoryEvent,
    FraudFinding, FraudFindingAuditEvent, FraudScanRun,
)

router = APIRouter(tags=["fraud-risk-screening"])


class FraudReview(BaseModel):
    decision: str = Field(pattern="^(INVESTIGATING|CONFIRMED_ANOMALY|CLEARED)$")
    reason: str = Field(min_length=5, max_length=500)


def _normal(value: str | None) -> str:
    return " ".join((value or "").casefold().split())


def _age(dob: str | None, today: date) -> int | None:
    try:
        born = date.fromisoformat(dob or "")
        if born > today:
            return None
        return today.year - born.year - ((today.month, today.day) < (born.month, born.day))
    except (TypeError, ValueError):
        return None


def _fingerprint(rule: str, citizen_id: str, related_id: str | None) -> str:
    pair = "|".join(sorted([citizen_id, related_id or ""]))
    return hashlib.sha256(f"{rule}|{pair}".encode("utf-8")).hexdigest()


def _finding_out(row: FraudFinding) -> dict:
    try:
        evidence = json.loads(row.evidence_json or "{}")
    except json.JSONDecodeError:
        evidence = {"note": "Evidence could not be decoded"}
    return {
        "finding_id": row.finding_id,
        "citizen_id": row.citizen_id,
        "related_citizen_id": row.related_citizen_id,
        "rule_code": row.rule_code,
        "severity": row.severity,
        "risk_score": row.risk_score,
        "summary": row.summary,
        "evidence": evidence,
        "status": row.status,
        "first_seen_at": row.first_seen_at,
        "last_seen_at": row.last_seen_at,
        "reviewed_by": row.reviewed_by,
        "review_reason": row.review_reason,
        "reviewed_at": row.reviewed_at,
    }


def _run_screen(db: Session, staff_id: str) -> dict:
    citizens = db.scalars(select(Citizen).where(Citizen.data_classification == "SYNTHETIC")).all()
    # Enrolment applications in this demonstrator must use the reserved
    # fictional identifier namespace. Do not inspect arbitrary/live-looking rows.
    applications = [
        app for app in db.scalars(
            select(EnrolmentApplication).order_by(EnrolmentApplication.created_at)
        ).all()
        if re.fullmatch(r"00000-\d{7}-\d", _normal(app.cnic))
    ]
    links = db.scalars(select(FamilyRelationship)).all()
    history = db.scalars(select(FamilyMemberHistoryEvent)).all()
    today = date.today()
    by_id = {c.citizen_id: c for c in citizens}
    citizen_by_identifier = {_normal(c.cnic): c.citizen_id for c in citizens}
    application_by_id = {app.application_id: app for app in applications}
    pending: list[dict] = []

    def emit(citizen_id: str, rule: str, severity: str, score: int, summary: str,
             evidence: dict, related_id: str | None = None) -> None:
        pending.append({
            "fingerprint": _fingerprint(rule, citizen_id, related_id),
            "citizen_id": citizen_id, "related_citizen_id": related_id,
            "rule_code": rule, "severity": severity, "risk_score": score,
            "summary": summary, "evidence_json": json.dumps(evidence, sort_keys=True),
        })

    # Identity/profile duplicates: exact CNIC matches across the citizen and
    # enrolment tables, plus exact normalized name + DOB + gender matches.
    identity_keys: dict[str, list[tuple[str, str]]] = defaultdict(list)
    profile_keys: dict[tuple[str, str, str], list[tuple[str, str]]] = defaultdict(list)
    for citizen in citizens:
        identity_keys[_normal(citizen.cnic)].append(("CITIZEN", citizen.citizen_id))
        profile_keys[(_normal(citizen.full_name), _normal(citizen.date_of_birth), _normal(citizen.gender))].append(("CITIZEN", citizen.citizen_id))
        try:
            born = date.fromisoformat(citizen.date_of_birth)
            if born > today:
                emit(citizen.citizen_id, "FUTURE_DATE_OF_BIRTH", "HIGH", 70,
                     "Date of birth is later than the scan date.", {"date_of_birth": citizen.date_of_birth})
        except (TypeError, ValueError):
            emit(citizen.citizen_id, "INVALID_DATE_OF_BIRTH", "MEDIUM", 45,
                 "Date of birth is not a valid calendar date.", {"date_of_birth": citizen.date_of_birth})
    for app in applications:
        identity_keys[_normal(app.cnic)].append(("APPLICATION", app.application_id))
        profile_keys[(_normal(app.full_name), _normal(app.date_of_birth), _normal(app.gender))].append(("APPLICATION", app.application_id))
    for key, entries in identity_keys.items():
        citizen_ids = [entry[1] for entry in entries if entry[0] == "CITIZEN"]
        if len(entries) > 1 and citizen_ids:
            for citizen_id in citizen_ids:
                emit(citizen_id, "DUPLICATE_IDENTITY_IDENTIFIER", "CRITICAL", 90,
                     "The same normalized identity identifier appears in multiple records.",
                     {"matching_record_count": len(entries), "record_types": [x[0] for x in entries]})
    for key, entries in profile_keys.items():
        citizen_ids = [entry[1] for entry in entries if entry[0] == "CITIZEN"]
        application_ids = [entry[1] for entry in entries if entry[0] == "APPLICATION"]
        if len(entries) > 1 and citizen_ids and key[0] and key[1]:
            for citizen_id in citizen_ids:
                other = next((x[1] for x in entries if x[0] == "CITIZEN" and x[1] != citizen_id), None)
                emit(citizen_id, "DUPLICATE_PROFILE_ATTRIBUTES", "HIGH", 65,
                     "Another record has the same normalized name, date of birth, and gender.",
                     {"matching_record_count": len(entries), "name_and_birthdate_match": True,
                      "application_record_count": len(application_ids),
                      "application_ids": application_ids[:25]}, other)

        # Repeated application profiles are independently visible when at
        # least one application can be safely anchored to a synthetic citizen.
        if len(application_ids) >= 2 and key[0] and key[1]:
            anchors = set()
            for application_id in application_ids:
                app = application_by_id[application_id]
                if app.citizen_id in by_id:
                    anchors.add(app.citizen_id)
                matched_citizen = citizen_by_identifier.get(_normal(app.cnic))
                if matched_citizen:
                    anchors.add(matched_citizen)
            for citizen_id in anchors:
                emit(citizen_id, "REPEATED_ENROLMENT_PROFILE", "MEDIUM", 55,
                     "Multiple enrolment applications share the same normalized name, date of birth, and gender.",
                     {"application_count": len(application_ids),
                      "application_ids": application_ids[:25],
                      "distinct_centre_count": len({application_by_id[x].centre_id for x in application_ids}),
                      "application_statuses": sorted({application_by_id[x].status for x in application_ids}),
                      "exact_profile_values_withheld": True})

    # Coordinated submission bursts are grouped by centre and submitting
    # account. A burst is only emitted for a linked synthetic citizen and
    # includes aggregate evidence rather than profile values.
    submission_groups: dict[tuple[str, str], list[EnrolmentApplication]] = defaultdict(list)
    for app in applications:
        if app.created_at and app.centre_id and app.submitted_by:
            submission_groups[(app.centre_id, app.submitted_by)].append(app)
    for (centre_id, submitter), group in submission_groups.items():
        ordered = sorted(group, key=lambda app: app.created_at)
        left = 0
        best_window: list[EnrolmentApplication] = []
        best_profile_count = 0
        for right, current in enumerate(ordered):
            while left <= right and (current.created_at - ordered[left].created_at).total_seconds() > 1800:
                left += 1
            window = ordered[left:right + 1]
            profile_count = len({
                (_normal(app.full_name), _normal(app.date_of_birth), _normal(app.gender))
                for app in window
            })
            if len(window) >= 5 and profile_count >= 4 and (
                len(window), profile_count
            ) > (len(best_window), best_profile_count):
                best_window = window
                best_profile_count = profile_count
        if not best_window:
            continue
        anchors = set()
        for app in best_window:
            if app.citizen_id in by_id:
                anchors.add(app.citizen_id)
            matched_citizen = citizen_by_identifier.get(_normal(app.cnic))
            if matched_citizen:
                anchors.add(matched_citizen)
        for citizen_id in anchors:
            emit(citizen_id, "COORDINATED_ENROLMENT_BURST", "MEDIUM", 50,
                 "Several distinct synthetic enrolment profiles were submitted by one account at one centre within a short window.",
                 {"application_count_in_30_minutes": len(best_window),
                  "distinct_profile_count": best_profile_count,
                  "centre_id": centre_id, "submitting_staff_id": submitter,
                  "application_ids": [app.application_id for app in best_window[:25]],
                  "window_minutes": 30,
                  "interpretation": "Batch processing may be legitimate; verify staffing and source records."})

    # Family link structural checks.
    pair_groups: dict[tuple[str, str], list[FamilyRelationship]] = defaultdict(list)
    graph: dict[str, list[str]] = defaultdict(list)
    network: dict[str, set[str]] = defaultdict(set)
    degree: dict[str, int] = defaultdict(int)
    for link in links:
        a, b = link.requester_citizen_id, link.related_citizen_id
        if a == b:
            if a in by_id:
                emit(a, "SELF_RELATIONSHIP", "HIGH", 75,
                     "A family relationship points from a citizen back to the same citizen.",
                     {"relationship_id": link.relationship_id})
            continue
        pair_groups[tuple(sorted((a, b)))].append(link)
        if a in by_id and b in by_id:
            network[a].add(b)
            network[b].add(a)
        if a in by_id:
            degree[a] += 1
        if b in by_id:
            degree[b] += 1
        # The stored relationship is from requester to related citizen.
        if a in by_id and b in by_id:
            if link.relationship_type == "PARENT":
                graph[a].append(b)
            elif link.relationship_type == "CHILD":
                graph[b].append(a)
        if link.relationship_type in {"PARENT", "CHILD"} and a in by_id and b in by_id:
            parent_id, child_id = (a, b) if link.relationship_type == "PARENT" else (b, a)
            parent_age = _age(by_id[parent_id].date_of_birth, today)
            child_age = _age(by_id[child_id].date_of_birth, today)
            if parent_age is not None and child_age is not None:
                gap = parent_age - child_age
                if gap < 12 or gap > 80:
                    emit(parent_id, "IMPLAUSIBLE_PARENT_CHILD_AGE_GAP", "HIGH", 70,
                         "The recorded parent/child age gap is outside the configured screening range.",
                         {"parent_age_years": parent_age, "child_age_years": child_age,
                          "age_gap_years": gap, "screening_range_years": "12–80"}, child_id)
                    emit(child_id, "IMPLAUSIBLE_PARENT_CHILD_AGE_GAP", "HIGH", 70,
                         "The recorded parent/child age gap is outside the configured screening range.",
                         {"parent_age_years": parent_age, "child_age_years": child_age,
                          "age_gap_years": gap, "screening_range_years": "12–80"}, parent_id)
    for pair, group in pair_groups.items():
        if len(group) > 1:
            for citizen_id in pair:
                if citizen_id in by_id:
                    related = pair[1] if citizen_id == pair[0] else pair[0]
                    emit(citizen_id, "DUPLICATE_FAMILY_LINK", "MEDIUM", 50,
                         "More than one approved relationship connects the same two citizens.",
                         {"relationship_ids": [x.relationship_id for x in group]}, related)

    # Directed parent-to-child cycle detection uses an iterative DFS so a
    # large synthetic family graph cannot exhaust Python's recursion limit.
    colors: dict[str, int] = {}  # 0/unset=white, 1=gray, 2=black
    parents: dict[str, str | None] = {}
    cycle_nodes: set[str] = set()
    for root in graph:
        if colors.get(root, 0):
            continue
        colors[root] = 1
        parents[root] = None
        frames = [(root, iter(graph.get(root, [])))]
        while frames:
            node, children = frames[-1]
            try:
                nxt = next(children)
            except StopIteration:
                colors[node] = 2
                frames.pop()
                continue
            color = colors.get(nxt, 0)
            if color == 0:
                parents[nxt] = node
                colors[nxt] = 1
                frames.append((nxt, iter(graph.get(nxt, []))))
            elif color == 1:
                cycle_nodes.add(nxt)
                cursor = node
                while cursor != nxt and cursor is not None:
                    cycle_nodes.add(cursor)
                    cursor = parents.get(cursor)
    for citizen_id in cycle_nodes:
        emit(citizen_id, "FAMILY_LINEAGE_CYCLE", "HIGH", 75,
             "Parent/child edges form a directed cycle in the family graph.",
             {"cycle_detected": True})

    # Connected components can expose family networks spanning multiple
    # declared family references. These are weak leads: blended families,
    # adoption, migration, and administrative corrections can be legitimate.
    seen_network: set[str] = set()
    for root in network:
        if root in seen_network:
            continue
        component: set[str] = set()
        stack = [root]
        seen_network.add(root)
        while stack:
            current = stack.pop()
            component.add(current)
            for neighbor in network[current]:
                if neighbor not in seen_network:
                    seen_network.add(neighbor)
                    stack.append(neighbor)
        refs = {_normal(by_id[cid].family_id) for cid in component if _normal(by_id[cid].family_id)}
        cross_reference_edges = sum(
            1 for cid in component for neighbor in network[cid]
            if cid < neighbor and by_id[cid].family_id and by_id[neighbor].family_id
            and _normal(by_id[cid].family_id) != _normal(by_id[neighbor].family_id)
        )
        if len(component) >= 8 and len(refs) >= 3 and cross_reference_edges >= 2:
            for citizen_id in component:
                emit(citizen_id, "CROSS_FAMILY_CONNECTED_NETWORK", "MEDIUM", 40,
                     "This citizen belongs to a connected family network spanning several declared family references.",
                     {"connected_member_count": len(component),
                      "distinct_family_reference_count": len(refs),
                      "cross_reference_relationship_count": cross_reference_edges,
                      "family_reference_values_withheld": True,
                      "interpretation": "May reflect legitimate blended or extended families; human review required."})

    # Orphan records and unusually large family-reference clusters are weak
    # signals only; they are never treated as proof of a fictitious record.
    family_groups: dict[str, list[Citizen]] = defaultdict(list)
    for citizen in citizens:
        if citizen.family_id:
            family_groups[_normal(citizen.family_id)].append(citizen)
        if degree[citizen.citizen_id] == 0:
            emit(citizen.citizen_id, "NO_APPROVED_FAMILY_LINKS", "LOW", 15,
                 "No approved family relationship is currently connected to this record.",
                 {"approved_relationship_count": 0, "interpretation": "May be legitimate; review only if relevant."})
    for family_ref, members in family_groups.items():
        if len(members) >= 9:
            for citizen in members:
                emit(citizen.citizen_id, "LARGE_FAMILY_REFERENCE_CLUSTER", "MEDIUM", 40,
                     "A family reference is associated with an unusually large number of synthetic records.",
                     {"member_count": len(members), "screening_threshold": 9})
        districts = { _normal(member.district) for member in members if member.district }
        if len(districts) >= 3:
            for citizen in members:
                emit(citizen.citizen_id, "FAMILY_REFERENCE_SPANS_DISTRICTS", "LOW", 25,
                     "A family reference spans several districts; verify whether the shared reference is intentional.",
                     {"distinct_district_count": len(districts), "interpretation": "May reflect normal family mobility."})

    address_groups: dict[str, list[Citizen]] = defaultdict(list)
    for citizen in citizens:
        address = _normal(citizen.present_address)
        if address:
            address_groups[address].append(citizen)
    for members in address_groups.values():
        family_refs = {member.family_id for member in members if member.family_id}
        if len(members) >= 5 and len(family_refs) >= 3:
            for citizen in members:
                emit(citizen.citizen_id, "SHARED_ADDRESS_MULTI_FAMILY_CLUSTER", "MEDIUM", 35,
                     "A present address is shared by several citizens from different family references.",
                     {"record_count": len(members), "distinct_family_references": len(family_refs),
                      "address_value_withheld": True})

    # Historical death annotations are not legal proof. Flag only a status
    # mismatch so an authorized officer can reconcile the demonstration data.
    deceased_ids = {event.citizen_id for event in history if event.event_type == "DECEASED_RECORDED"}
    for citizen_id in deceased_ids:
        citizen = by_id.get(citizen_id)
        if citizen and citizen.identity_status == "ACTIVE":
            emit(citizen_id, "DECEASED_ANNOTATION_ACTIVE_STATUS", "MEDIUM", 45,
                 "A deceased historical annotation coexists with an ACTIVE synthetic identity status.",
                 {"identity_status": citizen.identity_status, "annotation_is_not_legal_proof": True})

    existing = {row.fingerprint: row for row in db.scalars(select(FraudFinding)).all()}
    now = datetime.now(timezone.utc)
    created = 0
    touched: set[str] = set()
    for item in pending:
        fingerprint = item["fingerprint"]
        row = existing.get(fingerprint)
        if row is None:
            row = FraudFinding(finding_id=str(uuid.uuid4()), **item,
                               status="OPEN", first_seen_at=now, last_seen_at=now)
            db.add(row)
            db.flush()
            db.add(FraudFindingAuditEvent(
                finding_id=row.finding_id, event_type="DETECTED",
                actor_id=staff_id, details=f"Automated rule {row.rule_code} produced a review lead.",
            ))
            existing[fingerprint] = row
            created += 1
        else:
            row.last_seen_at = now
            row.severity = item["severity"]
            row.risk_score = item["risk_score"]
            row.summary = item["summary"]
            row.evidence_json = item["evidence_json"]
            if row.status == "STALE":
                row.status = "OPEN"
                row.reviewed_by = None
                row.review_reason = None
                row.reviewed_at = None
                db.add(FraudFindingAuditEvent(
                    finding_id=row.finding_id, event_type="REOBSERVED",
                    actor_id=staff_id,
                    details="The rule matched again in a later scan; the finding was reopened for review.",
                ))
        touched.add(fingerprint)

    # Findings absent from a completed scan are retained for audit but marked
    # STALE. They are not silently deleted and no longer contribute to triage.
    for fingerprint, row in existing.items():
        if fingerprint not in touched and row.status not in {"CLEARED", "STALE"}:
            row.status = "STALE"
            db.add(FraudFindingAuditEvent(
                finding_id=row.finding_id, event_type="NO_LONGER_OBSERVED",
                actor_id=staff_id,
                details="The latest completed screening run did not reproduce this rule; historical evidence is retained.",
            ))

    run = FraudScanRun(
        run_id=str(uuid.uuid4()), initiated_by=staff_id,
        scanned_records=len(citizens) + len(applications),
        findings_created=created, started_at=now,
    )
    db.add(run)
    db.commit()
    return {
        "run_id": run.run_id, "scanned_records": run.scanned_records,
        "findings_created": created, "findings_observed": len(touched),
        "completed_at": now, "data_classification": "SYNTHETIC",
        "note": "Findings are risk indicators for human review, not fraud determinations.",
    }


@router.post("/api/v1/centres/fraud-scans", status_code=201)
def run_fraud_scan(staff: dict = Depends(require_centre_staff), db: Session = Depends(get_db)):
    require_role(staff, "NADRA_ADMIN")
    return _run_screen(db, staff["staff_id"])


@router.get("/api/v1/centres/fraud-findings")
def list_fraud_findings(
    status: str = Query(default="OPEN", pattern="^(OPEN|INVESTIGATING|CONFIRMED_ANOMALY|CLEARED|STALE|ALL)$"),
    severity: str | None = Query(default=None, pattern="^(LOW|MEDIUM|HIGH|CRITICAL)$"),
    limit: int = Query(default=100, ge=1, le=250),
    staff: dict = Depends(require_centre_staff),
    db: Session = Depends(get_db),
):
    require_role(staff, "NADRA_ADMIN")
    stmt = select(FraudFinding)
    if status != "ALL":
        stmt = stmt.where(FraudFinding.status == status)
    if severity:
        stmt = stmt.where(FraudFinding.severity == severity)
    rows = db.scalars(stmt.order_by(FraudFinding.risk_score.desc(), FraudFinding.last_seen_at.desc()).limit(limit)).all()
    return [_finding_out(row) for row in rows]


@router.get("/api/v1/centres/fraud-risk-summary")
def fraud_risk_summary(
    limit: int = Query(default=25, ge=1, le=100),
    staff: dict = Depends(require_centre_staff),
    db: Session = Depends(get_db),
):
    """Return explainable, person-level triage summaries; this is not a probability."""
    require_role(staff, "NADRA_ADMIN")
    rows = db.scalars(select(FraudFinding).where(
        FraudFinding.status.notin_(["CLEARED", "STALE"]),
    )).all()
    grouped: dict[str, list[FraudFinding]] = defaultdict(list)
    for row in rows:
        grouped[row.citizen_id].append(row)

    severity_rank = {"LOW": 1, "MEDIUM": 2, "HIGH": 3, "CRITICAL": 4}
    summaries = []
    for citizen_id, findings in grouped.items():
        rules = sorted({row.rule_code for row in findings})
        # The highest single rule score anchors the summary; each additional
        # independent rule contributes a small capped increment. This is an
        # operational prioritisation index, not a statistical fraud likelihood.
        base = max((row.risk_score for row in findings), default=0)
        score = min(100, base + max(0, len(rules) - 1) * 5)
        summaries.append({
            "citizen_id": citizen_id,
            "risk_index": score,
            "index_label": "triage index; not a probability",
            "finding_count": len(findings),
            "distinct_rule_count": len(rules),
            "rule_codes": rules,
            "highest_severity": max(
                (row.severity for row in findings),
                key=lambda value: severity_rank.get(value, 0),
                default="LOW",
            ),
            "open_count": sum(row.status == "OPEN" for row in findings),
            "investigating_count": sum(row.status == "INVESTIGATING" for row in findings),
            "confirmed_anomaly_count": sum(row.status == "CONFIRMED_ANOMALY" for row in findings),
            "last_observed_at": max(row.last_seen_at for row in findings),
        })
    summaries.sort(key=lambda item: (item["risk_index"], item["finding_count"]), reverse=True)
    return summaries[:limit]


@router.get("/api/v1/centres/fraud-scans")
def list_fraud_scans(
    limit: int = Query(default=20, ge=1, le=100),
    staff: dict = Depends(require_centre_staff),
    db: Session = Depends(get_db),
):
    require_role(staff, "NADRA_ADMIN")
    rows = db.scalars(select(FraudScanRun).order_by(FraudScanRun.started_at.desc()).limit(limit)).all()
    return [{
        "run_id": row.run_id, "initiated_by": row.initiated_by,
        "scanned_records": row.scanned_records, "findings_created": row.findings_created,
        "started_at": row.started_at,
    } for row in rows]


@router.post("/api/v1/centres/fraud-findings/{finding_id}/review")
def review_fraud_finding(
    finding_id: str,
    payload: FraudReview,
    staff: dict = Depends(require_centre_staff),
    db: Session = Depends(get_db),
):
    require_role(staff, "NADRA_ADMIN")
    row = db.get(FraudFinding, finding_id)
    if not row:
        raise HTTPException(status_code=404, detail="Fraud screening finding not found")
    row.status = payload.decision
    row.reviewed_by = staff["staff_id"]
    row.review_reason = payload.reason.strip()
    row.reviewed_at = datetime.now(timezone.utc)
    db.add(FraudFindingAuditEvent(
        finding_id=row.finding_id, event_type=payload.decision,
        actor_id=staff["staff_id"], details=payload.reason.strip(),
    ))
    db.commit()
    db.refresh(row)
    return _finding_out(row)


@router.get("/api/v1/centres/fraud-findings/{finding_id}/audit")
def audit_fraud_finding(
    finding_id: str,
    staff: dict = Depends(require_centre_staff),
    db: Session = Depends(get_db),
):
    require_role(staff, "NADRA_ADMIN")
    if not db.get(FraudFinding, finding_id):
        raise HTTPException(status_code=404, detail="Fraud screening finding not found")
    events = db.scalars(select(FraudFindingAuditEvent).where(
        FraudFindingAuditEvent.finding_id == finding_id,
    ).order_by(FraudFindingAuditEvent.event_id)).all()
    return [{
        "event_id": event.event_id, "event_type": event.event_type,
        "actor_id": event.actor_id, "details": event.details,
        "occurred_at": event.occurred_at,
    } for event in events]


# Investigation case management is deliberately separate from automated screening:
# creating or resolving a case never changes a citizen or finding's legal status.
from .models import (
    FraudInvestigationCase, FraudCaseFinding, FraudCaseEvidence, FraudCaseAuditEvent,
)


class FraudCaseCreate(BaseModel):
    title: str = Field(min_length=4, max_length=160)
    summary: str = Field(default="", max_length=1000)
    priority: str = Field(default="MEDIUM", pattern="^(LOW|MEDIUM|HIGH|CRITICAL)$")
    finding_ids: list[str] = Field(min_length=1, max_length=50)


class FraudCaseAssignment(BaseModel):
    assigned_to: str | None = Field(default=None, max_length=80)


class FraudCaseStatus(BaseModel):
    status: str = Field(pattern="^(OPEN|IN_REVIEW|RESOLVED|CLOSED)$")
    reason: str = Field(min_length=5, max_length=500)


class FraudCaseEvidenceInput(BaseModel):
    note: str = Field(min_length=5, max_length=2000)
    finding_id: str | None = None
    source_reference: str | None = Field(default=None, max_length=240)


class FraudCaseAttachFinding(BaseModel):
    finding_id: str


def _case_event(db: Session, case_id: str, staff_id: str, event_type: str, details: str) -> None:
    db.add(FraudCaseAuditEvent(
        case_id=case_id, actor_id=staff_id, event_type=event_type, details=details,
    ))


def _case_out(db: Session, row: FraudInvestigationCase, include_detail: bool = False) -> dict:
    links = db.scalars(select(FraudCaseFinding).where(
        FraudCaseFinding.case_id == row.case_id,
    ).order_by(FraudCaseFinding.added_at)).all()
    result = {
        "case_id": row.case_id, "title": row.title, "summary": row.summary,
        "status": row.status, "priority": row.priority, "assigned_to": row.assigned_to,
        "created_by": row.created_by, "created_at": row.created_at,
        "updated_at": row.updated_at, "closed_at": row.closed_at,
        "finding_count": len(links), "finding_ids": [link.finding_id for link in links],
    }
    if include_detail:
        findings = [db.get(FraudFinding, link.finding_id) for link in links]
        evidence = db.scalars(select(FraudCaseEvidence).where(
            FraudCaseEvidence.case_id == row.case_id,
        ).order_by(FraudCaseEvidence.recorded_at)).all()
        events = db.scalars(select(FraudCaseAuditEvent).where(
            FraudCaseAuditEvent.case_id == row.case_id,
        ).order_by(FraudCaseAuditEvent.event_id)).all()
        result.update({
            "findings": [_finding_out(item) for item in findings if item],
            "evidence": [{
                "evidence_id": item.evidence_id, "finding_id": item.finding_id,
                "note": item.note, "source_reference": item.source_reference,
                "recorded_by": item.recorded_by, "recorded_at": item.recorded_at,
            } for item in evidence],
            "audit": [{
                "event_id": item.event_id, "event_type": item.event_type,
                "actor_id": item.actor_id, "details": item.details,
                "occurred_at": item.occurred_at,
            } for item in events],
        })
    return result


@router.post("/api/v1/centres/fraud-cases", status_code=201)
def create_fraud_case(
    payload: FraudCaseCreate,
    staff: dict = Depends(require_centre_staff),
    db: Session = Depends(get_db),
):
    require_role(staff, "NADRA_ADMIN")
    finding_ids = list(dict.fromkeys(payload.finding_ids))
    findings = db.scalars(select(FraudFinding).where(
        FraudFinding.finding_id.in_(finding_ids),
    )).all()
    if len(findings) != len(finding_ids):
        raise HTTPException(status_code=404, detail="One or more screening findings were not found")
    # Every finding is anchored to a synthetic citizen by the screening schema.
    if any(not db.get(Citizen, item.citizen_id) or
           db.get(Citizen, item.citizen_id).data_classification != "SYNTHETIC"
           for item in findings):
        raise HTTPException(status_code=403, detail="Cases may contain synthetic findings only")
    now = datetime.now(timezone.utc)
    row = FraudInvestigationCase(
        case_id=str(uuid.uuid4()), title=payload.title.strip(),
        summary=payload.summary.strip(), priority=payload.priority,
        status="OPEN", created_by=staff["staff_id"], created_at=now, updated_at=now,
    )
    db.add(row)
    db.flush()
    _case_event(db, row.case_id, staff["staff_id"], "CASE_CREATED",
                "Investigation case created from synthetic screening findings.")
    for finding in findings:
        db.add(FraudCaseFinding(
            link_id=str(uuid.uuid4()), case_id=row.case_id,
            finding_id=finding.finding_id, added_by=staff["staff_id"],
        ))
        _case_event(db, row.case_id, staff["staff_id"], "FINDING_ATTACHED",
                    "Attached screening finding " + finding.finding_id)
    db.commit()
    db.refresh(row)
    return _case_out(db, row)


@router.get("/api/v1/centres/fraud-cases")
def list_fraud_cases(
    status: str = Query(default="ALL", pattern="^(OPEN|IN_REVIEW|RESOLVED|CLOSED|ALL)$"),
    limit: int = Query(default=100, ge=1, le=250),
    staff: dict = Depends(require_centre_staff),
    db: Session = Depends(get_db),
):
    require_role(staff, "NADRA_ADMIN")
    stmt = select(FraudInvestigationCase)
    if status != "ALL":
        stmt = stmt.where(FraudInvestigationCase.status == status)
    rows = db.scalars(stmt.order_by(
        FraudInvestigationCase.updated_at.desc(),
    ).limit(limit)).all()
    return [_case_out(db, row) for row in rows]


@router.get("/api/v1/centres/fraud-cases/{case_id}")
def get_fraud_case(
    case_id: str,
    staff: dict = Depends(require_centre_staff),
    db: Session = Depends(get_db),
):
    require_role(staff, "NADRA_ADMIN")
    row = db.get(FraudInvestigationCase, case_id)
    if not row:
        raise HTTPException(status_code=404, detail="Investigation case not found")
    return _case_out(db, row, include_detail=True)


@router.post("/api/v1/centres/fraud-cases/{case_id}/assignment")
def assign_fraud_case(
    case_id: str,
    payload: FraudCaseAssignment,
    staff: dict = Depends(require_centre_staff),
    db: Session = Depends(get_db),
):
    require_role(staff, "NADRA_ADMIN")
    row = db.get(FraudInvestigationCase, case_id)
    if not row:
        raise HTTPException(status_code=404, detail="Investigation case not found")
    assignee = payload.assigned_to.strip() if payload.assigned_to else None
    if assignee == "":
        assignee = None
    row.assigned_to = assignee
    row.updated_at = datetime.now(timezone.utc)
    _case_event(db, case_id, staff["staff_id"], "ASSIGNED",
                "Assigned to " + (assignee or "unassigned"))
    db.commit()
    db.refresh(row)
    return _case_out(db, row)


@router.post("/api/v1/centres/fraud-cases/{case_id}/status")
def update_fraud_case_status(
    case_id: str,
    payload: FraudCaseStatus,
    staff: dict = Depends(require_centre_staff),
    db: Session = Depends(get_db),
):
    require_role(staff, "NADRA_ADMIN")
    row = db.get(FraudInvestigationCase, case_id)
    if not row:
        raise HTTPException(status_code=404, detail="Investigation case not found")
    previous = row.status
    row.status = payload.status
    row.updated_at = datetime.now(timezone.utc)
    row.closed_at = row.updated_at if payload.status in {"RESOLVED", "CLOSED"} else None
    _case_event(db, case_id, staff["staff_id"], "STATUS_CHANGED",
                previous + " -> " + payload.status + ": " + payload.reason.strip())
    db.commit()
    db.refresh(row)
    return _case_out(db, row)


@router.post("/api/v1/centres/fraud-cases/{case_id}/findings", status_code=201)
def attach_fraud_case_finding(
    case_id: str,
    payload: FraudCaseAttachFinding,
    staff: dict = Depends(require_centre_staff),
    db: Session = Depends(get_db),
):
    require_role(staff, "NADRA_ADMIN")
    row = db.get(FraudInvestigationCase, case_id)
    finding = db.get(FraudFinding, payload.finding_id)
    if not row:
        raise HTTPException(status_code=404, detail="Investigation case not found")
    if not finding:
        raise HTTPException(status_code=404, detail="Screening finding not found")
    citizen = db.get(Citizen, finding.citizen_id)
    if not citizen or citizen.data_classification != "SYNTHETIC":
        raise HTTPException(status_code=403, detail="Cases may contain synthetic findings only")
    exists = db.scalar(select(FraudCaseFinding).where(
        FraudCaseFinding.case_id == case_id,
        FraudCaseFinding.finding_id == finding.finding_id,
    ))
    if exists:
        raise HTTPException(status_code=409, detail="Finding is already attached to this case")
    db.add(FraudCaseFinding(
        link_id=str(uuid.uuid4()), case_id=case_id,
        finding_id=finding.finding_id, added_by=staff["staff_id"],
    ))
    row.updated_at = datetime.now(timezone.utc)
    _case_event(db, case_id, staff["staff_id"], "FINDING_ATTACHED",
                "Attached screening finding " + finding.finding_id)
    db.commit()
    db.refresh(row)
    return _case_out(db, row)


@router.post("/api/v1/centres/fraud-cases/{case_id}/evidence", status_code=201)
def add_fraud_case_evidence(
    case_id: str,
    payload: FraudCaseEvidenceInput,
    staff: dict = Depends(require_centre_staff),
    db: Session = Depends(get_db),
):
    require_role(staff, "NADRA_ADMIN")
    row = db.get(FraudInvestigationCase, case_id)
    if not row:
        raise HTTPException(status_code=404, detail="Investigation case not found")
    finding_id = payload.finding_id
    if finding_id:
        attached = db.scalar(select(FraudCaseFinding).where(
            FraudCaseFinding.case_id == case_id,
            FraudCaseFinding.finding_id == finding_id,
        ))
        if not attached:
            raise HTTPException(status_code=400, detail="Evidence finding must already be attached to this case")
    note = payload.note.strip()
    if len(note) < 5:
        raise HTTPException(status_code=422, detail="Evidence note must contain at least five characters")
    source = payload.source_reference.strip() if payload.source_reference else None
    if source == "":
        source = None
    item = FraudCaseEvidence(
        evidence_id=str(uuid.uuid4()), case_id=case_id, finding_id=finding_id,
        note=note, source_reference=source, recorded_by=staff["staff_id"],
    )
    db.add(item)
    row.updated_at = datetime.now(timezone.utc)
    _case_event(db, case_id, staff["staff_id"], "EVIDENCE_RECORDED",
                "Officer evidence note recorded" + ((" for finding " + finding_id) if finding_id else ""))
    db.commit()
    db.refresh(item)
    return {
        "evidence_id": item.evidence_id, "case_id": case_id,
        "finding_id": item.finding_id, "note": item.note,
        "source_reference": item.source_reference,
        "recorded_by": item.recorded_by, "recorded_at": item.recorded_at,
    }
