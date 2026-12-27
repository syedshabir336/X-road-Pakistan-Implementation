import json
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool
from app.main import Base, app, db_session
from app.xroad_access import SERVICE_ID, XRoadCallerContext, trusted_xroad_context

TOKENS = {
 "admin":{"actor_id":"admin-1","role":"NATIONAL_ADMIN"},
 "deo":{"actor_id":"deo-1","role":"BALOCHISTAN_DEO","institution_id":"SYN-DEO-QUETTA"},
 "school":{"actor_id":"school-1","role":"SCHOOL_REGISTRAR","institution_id":"SYN-SCHOOL-1"},
 "school_unaffiliated":{"actor_id":"school-2","role":"SCHOOL_REGISTRAR","institution_id":"SYN-SCHOOL-2"},
 "fbise":{"actor_id":"fbise-1","role":"BOARD_OFFICER","institution_id":"SYN-FBISE-1"},
 "madrasa":{"actor_id":"madrasa-1","role":"MADRASA_REGISTRAR","institution_id":"SYN-MADRASA-1"},
 "wifaq":{"actor_id":"wifaq-1","role":"MADRASA_BOARD_OFFICER","institution_id":"SYN-WIFAQ-1"},
 "student_madrasa":{"actor_id":"student-madrasa-1","role":"STUDENT","student_ref":"SYN-STU-MADRASA-1"},
 "student_madrasa_khasa":{"actor_id":"student-madrasa-khasa","role":"STUDENT","student_ref":"SYN-STU-MADRASA-KHASA-1"},
 "student_madrasa_alia":{"actor_id":"student-madrasa-alia","role":"STUDENT","student_ref":"SYN-STU-MADRASA-ALIA-1"},
 "student_madrasa_almiya":{"actor_id":"student-madrasa-almiya","role":"STUDENT","student_ref":"SYN-STU-MADRASA-ALMIYA-1"},
 "student_fbise":{"actor_id":"student-fbise-1","role":"STUDENT","student_ref":"SYN-STU-FBISE-1"},
 "board":{"actor_id":"board-1","role":"BOARD_OFFICER","institution_id":"SYN-BISE-1"},
 "bbte":{"actor_id":"bbte-1","role":"BOARD_OFFICER","institution_id":"SYN-BBTE-1"},
 "ibcc":{"actor_id":"ibcc-1","role":"IBCC_OFFICER"},
 "uni":{"actor_id":"uni-1","role":"UNIVERSITY_REGISTRAR","institution_id":"SYN-UNI-1"},
 "hec":{"actor_id":"hec-1","role":"HEC_OFFICER"},
 "student":{"actor_id":"student-1","role":"STUDENT","student_ref":"SYN-STU-0001"},
 "student_bbte":{"actor_id":"student-bbte-1","role":"STUDENT","student_ref":"SYN-STU-BBTE-1"},
}
@pytest.fixture()
def client(monkeypatch):
 monkeypatch.setenv("EDUCATION_API_KEYS",json.dumps(TOKENS))
 engine=create_engine("sqlite://",connect_args={"check_same_thread":False},poolclass=StaticPool)
 TestingSession=sessionmaker(bind=engine,autoflush=False,expire_on_commit=False)
 Base.metadata.create_all(engine)
 def override_db():
  db=TestingSession()
  try: yield db
  finally: db.close()
 app.dependency_overrides[db_session]=override_db
 app.dependency_overrides[trusted_xroad_context]=lambda: XRoadCallerContext(
  "PAKISTAN-FUTURE/PROV/EDUCATION-SINDH/EDUCATION", SERVICE_ID, True, "test-correlation"
 )
 with TestClient(app) as c: yield c
 app.dependency_overrides.clear()
 Base.metadata.drop_all(engine)
 engine.dispose()
def h(token): return {"Authorization":f"Bearer {token}"}
def institution(c,iid,name,kind):
 r=c.post("/api/v1/education/institutions",headers=h("admin"),json={"institution_id":iid,"name":name,"institution_type":kind,"recognition_status":"RECOGNIZED"})
 assert r.status_code==201,r.text

def approve_university_campus(c, code="MAIN"):
 submitted=c.post("/api/v1/education/campuses",headers=h("uni"),json={"campus_code":code,"campus_name":"Synthetic Main Campus","city":"Karachi"})
 assert submitted.status_code==201,submitted.text
 decision=c.post(f"/api/v1/education/campuses/{submitted.json()['campus_id']}/decision",headers=h("hec"),json={"decision":"APPROVED","reason":"Synthetic campus approval"})
 assert decision.status_code==200,decision.text

def approve_university_program(c, program="BS Computer Science", level="UNDERGRADUATE"):
 approve_university_campus(c)
 submitted=c.post("/api/v1/education/program-recognitions",headers=h("uni"),json={"campus_code":"MAIN","program_code":"BSCS","program_title":program,"level":level,"valid_from":"2026-01-01","valid_until":"2035-12-31"})
 assert submitted.status_code==201,submitted.text
 decision=c.post(f"/api/v1/education/program-recognitions/{submitted.json()['recognition_id']}/decision",headers=h("hec"),json={"decision":"APPROVED","reason":"Synthetic program and campus approval"})
 assert decision.status_code==200,decision.text


def test_auth_required(client):
 assert client.get("/api/v1/education/audit").status_code==401

def test_full_school_bise_ibcc_university_hec_flow(client):
 institution(client,"SYN-SCHOOL-1","Synthetic School","SCHOOL")
 institution(client,"SYN-BISE-1","Synthetic Board","BISE")
 institution(client,"SYN-UNI-1","Synthetic University","UNIVERSITY")
 approve_university_program(client)
 student={"student_ref":"SYN-STU-0001","identity_subject_ref":"SYN-SUBJECT-0001","display_name":"Synthetic Student","date_of_birth":"2008-01-01"}
 assert client.post("/api/v1/education/students",headers=h("school"),json=student).status_code==201
 school=client.post("/api/v1/education/enrollments",headers=h("school"),json={"student_ref":student["student_ref"],"program":"Grade 9-10","level":"MATRIC","start_date":"2023-08-01"})
 assert school.status_code==201,school.text
 board=client.post("/api/v1/education/enrollments",headers=h("board"),json={"student_ref":student["student_ref"],"program":"BISE Matric Examination","level":"MATRIC","start_date":"2025-01-01"})
 assert board.status_code==201,board.text
 cert=client.post("/api/v1/education/credentials",headers=h("board"),json={"enrollment_id":board.json()["enrollment_id"],"credential_type":"MATRIC_CERTIFICATE","credential_number":"SYN-BISE-2025-0001","title":"Matriculation Certificate","award_date":"2025-06-01","result_summary":"A1","source_hash":"a"*64})
 assert cert.status_code==201,cert.text
 verify=client.post(f"/api/v1/education/credentials/{cert.json()['credential_id']}/verify",headers=h("board"),json={"decision":"VERIFIED","reason":"Synthetic board source record matched"})
 assert verify.status_code==200
 uni=client.post("/api/v1/education/enrollments",headers=h("uni"),json={"student_ref":student["student_ref"],"program":"BS Computer Science","level":"UNDERGRADUATE","start_date":"2026-09-01","campus_code":"MAIN"})
 assert uni.status_code==201,uni.text
 for i in range(8):
  semester=client.post(f"/api/v1/education/enrollments/{uni.json()['enrollment_id']}/semesters",headers=h("uni"),json={"academic_period":f"{2026+i//2}-{'FALL' if i%2==0 else 'SPRING'}","credits_attempted":15,"credits_earned":15,"gpa":3.7})
  assert semester.status_code==201,semester.text
 semesters=client.get(f"/api/v1/education/enrollments/{uni.json()['enrollment_id']}/semesters",headers=h("uni"))
 assert len(semesters.json())==8
 clearance=client.post(f"/api/v1/education/enrollments/{uni.json()['enrollment_id']}/graduation-assessment",headers=h("uni"),json={"minimum_credits":120,"minimum_gpa":2.0})
 assert clearance.status_code==200 and clearance.json()["status"]=="ELIGIBLE"
 degree=client.post("/api/v1/education/credentials",headers=h("uni"),json={"enrollment_id":uni.json()["enrollment_id"],"credential_type":"DEGREE","credential_number":"SYN-UNI-2030-0001","title":"BS Computer Science","award_date":"2030-06-01","result_summary":"CGPA 3.70","source_hash":"b"*64})
 assert degree.status_code==201,degree.text
 hec=client.post(f"/api/v1/education/credentials/{degree.json()['credential_id']}/verify",headers=h("uni"),json={"decision":"VERIFIED","reason":"Synthetic university source record confirmed"})
 assert hec.status_code==200
 for token,expected in [("school","SYN-SCHOOL-1"),("uni","SYN-UNI-1")]:
  history=client.get(f"/api/v1/education/students/{student['student_ref']}/history",headers=h(token))
  assert history.status_code==200 and len(history.json()["history"])==1
  assert history.json()["history"][0]["institution_id"]==expected
 all_history=client.get(f"/api/v1/education/students/{student['student_ref']}/history",headers=h("admin"))
 assert len(all_history.json()["history"])==3
 public=client.get(f"/api/v1/education/credentials/{degree.json()['credential_id']}/public-verification",headers={"X-Road-Purpose":"Synthetic credential status check for a user-requested education workflow."})
 assert public.status_code==200 and "student_ref" not in public.json()

def test_university_enrollment_requires_hec_program_approval(client):
 institution(client,"SYN-UNI-1","Synthetic University","UNIVERSITY")
 approve_university_campus(client)
 assert client.post("/api/v1/education/students",headers=h("uni"),json={"student_ref":"SYN-STU-0001","identity_subject_ref":"SYN-SUBJECT-0001","display_name":"Synthetic Student"}).status_code==201
 payload={"student_ref":"SYN-STU-0001","program":"BS Computer Science","level":"UNDERGRADUATE","start_date":"2027-01-01","campus_code":"MAIN"}
 assert client.post("/api/v1/education/enrollments",headers=h("uni"),json=payload).status_code==409
 submitted=client.post("/api/v1/education/program-recognitions",headers=h("uni"),json={"campus_code":"MAIN","program_code":"BSCS","program_title":"BS Computer Science","level":"UNDERGRADUATE","valid_from":"2028-01-01","valid_until":"2030-12-31"})
 assert submitted.status_code==201
 rejected=client.post(f"/api/v1/education/program-recognitions/{submitted.json()['recognition_id']}/decision",headers=h("hec"),json={"decision":"REJECTED","reason":"Synthetic documentation incomplete"})
 assert rejected.status_code==200
 assert client.post("/api/v1/education/enrollments",headers=h("uni"),json=payload).status_code==409
 approved=client.post("/api/v1/education/program-recognitions",headers=h("uni"),json={"campus_code":"MAIN","program_code":"BSCS-2","program_title":"BS Computer Science","level":"UNDERGRADUATE","valid_from":"2028-01-01","valid_until":"2030-12-31"})
 decision=client.post(f"/api/v1/education/program-recognitions/{approved.json()['recognition_id']}/decision",headers=h("hec"),json={"decision":"APPROVED","reason":"Synthetic program approval"})
 assert decision.status_code==200
 assert client.post("/api/v1/education/enrollments",headers=h("uni"),json=payload).status_code==409
 payload["start_date"]="2029-01-01"
 assert client.post("/api/v1/education/enrollments",headers=h("uni"),json=payload).status_code==201


def test_synthetic_identity_only(client):
 institution(client,"SYN-SCHOOL-1","Synthetic School","SCHOOL")
 r=client.post("/api/v1/education/students",headers=h("school"),json={"student_ref":"REAL-123","identity_subject_ref":"CNIC-123","display_name":"Not allowed"})
 assert r.status_code==422

def test_pending_institution_cannot_write(client):
 r=client.post("/api/v1/education/institutions",headers=h("admin"),json={"institution_id":"SYN-SCHOOL-1","name":"Pending School","institution_type":"SCHOOL"})
 assert r.status_code==201
 r=client.post("/api/v1/education/students",headers=h("school"),json={"student_ref":"SYN-STU-1","identity_subject_ref":"SYN-SUBJECT-1","display_name":"Synthetic"})
 assert r.status_code==403

def test_board_cannot_issue_for_school_enrollment(client):
 institution(client,"SYN-SCHOOL-1","Synthetic School","SCHOOL")
 institution(client,"SYN-BISE-1","Synthetic Board","BISE")
 institution(client,"SYN-UNI-1","Synthetic University","UNIVERSITY")
 client.post("/api/v1/education/students",headers=h("school"),json={"student_ref":"SYN-STU-1","identity_subject_ref":"SYN-SUBJECT-1","display_name":"Synthetic"})
 school=client.post("/api/v1/education/enrollments",headers=h("school"),json={"student_ref":"SYN-STU-1","program":"School","level":"MATRIC","start_date":"2024-01-01"})
 r=client.post("/api/v1/education/credentials",headers=h("board"),json={"enrollment_id":school.json()["enrollment_id"],"credential_type":"MATRIC_CERTIFICATE","credential_number":"SYN-BOARD-1","title":"Matric","award_date":"2025-01-01","source_hash":"a"*64})
 assert r.status_code==403


def test_ibcc_equivalence_application_lifecycle(client):
 institution(client,"SYN-SCHOOL-1","Synthetic School","SCHOOL")
 institution(client,"SYN-BISE-1","Synthetic Board","BISE")
 student={"student_ref":"SYN-STU-0001","identity_subject_ref":"SYN-SUBJECT-0001","display_name":"Synthetic Student"}
 assert client.post("/api/v1/education/students",headers=h("school"),json=student).status_code==201
 board=client.post("/api/v1/education/enrollments",headers=h("board"),json={"student_ref":student["student_ref"],"program":"BISE Matric Examination","level":"MATRIC","start_date":"2025-01-01"})
 assert board.status_code==201
 credential=client.post("/api/v1/education/credentials",headers=h("board"),json={"enrollment_id":board.json()["enrollment_id"],"credential_type":"MATRIC_CERTIFICATE","credential_number":"SYN-BISE-EQ-0001","title":"Matriculation Certificate","award_date":"2025-06-01","source_hash":"c"*64})
 assert credential.status_code==201
 cid=credential.json()["credential_id"]
 before=client.post("/api/v1/education/ibcc/applications",headers=h("student"),json={"credential_id":cid,"requested_equivalence":"SSC / Grade 10","purpose":"University admission"})
 assert before.status_code==409
 verified=client.post(f"/api/v1/education/credentials/{cid}/verify",headers=h("board"),json={"decision":"VERIFIED","reason":"Synthetic board source record matched"})
 assert verified.status_code==200
 application=client.post("/api/v1/education/ibcc/applications",headers=h("student"),json={"credential_id":cid,"requested_equivalence":"SSC / Grade 10","purpose":"University admission"})
 assert application.status_code==201,application.text
 aid=application.json()["application_id"]
 assert client.get("/api/v1/education/ibcc/applications",headers=h("student")).json()[0]["application_id"]==aid
 assert client.get("/api/v1/education/ibcc/applications",headers=h("ibcc")).status_code==200
 decision=client.post(f"/api/v1/education/ibcc/applications/{aid}/decision",headers=h("ibcc"),json={"decision":"APPROVED","reason":"Synthetic equivalence criteria satisfied"})
 assert decision.status_code==200 and decision.json()["status"]=="APPROVED"
 duplicate=client.post(f"/api/v1/education/ibcc/applications/{aid}/decision",headers=h("ibcc"),json={"decision":"REJECTED","reason":"Second decision attempt"})
 assert duplicate.status_code==409


def test_student_cannot_apply_for_another_students_credential(client):
 institution(client,"SYN-SCHOOL-1","Synthetic School","SCHOOL")
 institution(client,"SYN-BISE-1","Synthetic Board","BISE")
 assert client.post("/api/v1/education/students",headers=h("school"),json={"student_ref":"SYN-STU-0002","identity_subject_ref":"SYN-SUBJECT-0002","display_name":"Other Synthetic Student"}).status_code==201
 board=client.post("/api/v1/education/enrollments",headers=h("board"),json={"student_ref":"SYN-STU-0002","program":"BISE Matric Examination","level":"MATRIC","start_date":"2025-01-01"})
 credential=client.post("/api/v1/education/credentials",headers=h("board"),json={"enrollment_id":board.json()["enrollment_id"],"credential_type":"MATRIC_CERTIFICATE","credential_number":"SYN-BISE-EQ-0002","title":"Matriculation Certificate","award_date":"2025-06-01","source_hash":"d"*64})
 assert credential.status_code==201
 result=client.post("/api/v1/education/ibcc/applications",headers=h("student"),json={"credential_id":credential.json()["credential_id"],"requested_equivalence":"SSC"})
 assert result.status_code==404


def test_degree_requires_current_graduation_clearance(client):
 institution(client,"SYN-UNI-1","Synthetic University","UNIVERSITY")
 approve_university_program(client)
 assert client.post("/api/v1/education/students",headers=h("uni"),json={"student_ref":"SYN-STU-0001","identity_subject_ref":"SYN-SUBJECT-0001","display_name":"Synthetic Student"}).status_code==201
 enrollment=client.post("/api/v1/education/enrollments",headers=h("uni"),json={"student_ref":"SYN-STU-0001","program":"BS Computer Science","level":"UNDERGRADUATE","start_date":"2026-09-01","campus_code":"MAIN"})
 eid=enrollment.json()["enrollment_id"]
 degree_payload={"enrollment_id":eid,"credential_type":"DEGREE","credential_number":"SYN-DEGREE-NOCLEARANCE","title":"BS Computer Science","award_date":"2030-06-01","source_hash":"e"*64}
 assert client.post("/api/v1/education/credentials",headers=h("uni"),json=degree_payload).status_code==409
 semester=client.post(f"/api/v1/education/enrollments/{eid}/semesters",headers=h("uni"),json={"academic_period":"2026-FALL","credits_attempted":15,"credits_earned":12,"gpa":3.0})
 assert semester.status_code==201
 low=client.post(f"/api/v1/education/enrollments/{eid}/graduation-assessment",headers=h("uni"),json={"minimum_credits":120,"minimum_gpa":2.0})
 assert low.status_code==200 and low.json()["status"]=="NOT_ELIGIBLE"
 assert client.post("/api/v1/education/credentials",headers=h("uni"),json=degree_payload).status_code==409
 assert client.post(f"/api/v1/education/enrollments/{eid}/semesters",headers=h("uni"),json={"academic_period":"2026-FALL","credits_attempted":15,"credits_earned":15,"gpa":3.0}).status_code==409


def test_hec_can_suspend_and_reinstate_campus_and_program(client):
 institution(client,"SYN-UNI-1","Synthetic University","UNIVERSITY")
 approve_university_campus(client)
 campus=client.get("/api/v1/education/campuses",headers=h("hec")).json()[0]
 campus_id=campus["campus_id"]
 suspended=client.post(f"/api/v1/education/campuses/{campus_id}/status",headers=h("hec"),json={"action":"SUSPEND","reason":"Synthetic compliance review"})
 assert suspended.status_code==200 and suspended.json()["status"]=="SUSPENDED"
 assert client.post("/api/v1/education/program-recognitions",headers=h("uni"),json={"campus_code":"MAIN","program_code":"BSCS","program_title":"BS Computer Science","level":"UNDERGRADUATE","valid_from":"2026-01-01","valid_until":"2035-12-31"}).status_code==409
 assert client.post(f"/api/v1/education/campuses/{campus_id}/status",headers=h("hec"),json={"action":"SUSPEND","reason":"Duplicate suspension attempt"}).status_code==409
 reinstated=client.post(f"/api/v1/education/campuses/{campus_id}/status",headers=h("hec"),json={"action":"REINSTATE","reason":"Synthetic review completed"})
 assert reinstated.status_code==200 and reinstated.json()["status"]=="APPROVED"
 submitted=client.post("/api/v1/education/program-recognitions",headers=h("uni"),json={"campus_code":"MAIN","program_code":"BSCS","program_title":"BS Computer Science","level":"UNDERGRADUATE","valid_from":"2026-01-01","valid_until":"2035-12-31"})
 assert submitted.status_code==201
 rid=submitted.json()["recognition_id"]
 decision=client.post(f"/api/v1/education/program-recognitions/{rid}/decision",headers=h("hec"),json={"decision":"APPROVED","reason":"Synthetic approval"})
 assert decision.status_code==200
 suspended_program=client.post(f"/api/v1/education/program-recognitions/{rid}/status",headers=h("hec"),json={"action":"SUSPEND","reason":"Synthetic program audit"})
 assert suspended_program.status_code==200 and suspended_program.json()["status"]=="SUSPENDED"
 assert client.post(f"/api/v1/education/program-recognitions/{rid}/status",headers=h("hec"),json={"action":"REINSTATE","reason":"Synthetic audit closed"}).json()["status"]=="APPROVED"
 assert client.post(f"/api/v1/education/program-recognitions/{rid}/status",headers=h("hec"),json={"action":"REINSTATE","reason":"Repeated reinstatement"}).status_code==409
 audit=client.get("/api/v1/education/audit",headers=h("admin")).json()
 actions=[entry["action"] for entry in audit]
 assert "UNIVERSITY_CAMPUS_SUSPENDED" in actions
 assert "PROGRAM_RECOGNITION_SUSPENDED" in actions


def test_expired_recognition_can_be_renewed_with_new_record(client):
 institution(client,"SYN-UNI-1","Synthetic University","UNIVERSITY")
 approve_university_campus(client)
 old=client.post("/api/v1/education/program-recognitions",headers=h("uni"),json={"campus_code":"MAIN","program_code":"BSCS","program_title":"BS Computer Science","level":"UNDERGRADUATE","valid_from":"2020-01-01","valid_until":"2021-12-31"})
 assert old.status_code==201
 old_id=old.json()["recognition_id"]
 assert client.post(f"/api/v1/education/program-recognitions/{old_id}/decision",headers=h("hec"),json={"decision":"APPROVED","reason":"Historical synthetic approval"}).status_code==200
 listed=client.get("/api/v1/education/program-recognitions",headers=h("hec")).json()
 assert next(item for item in listed if item["recognition_id"]==old_id)["status"]=="EXPIRED"
 renewal=client.post("/api/v1/education/program-recognitions",headers=h("uni"),json={"campus_code":"MAIN","program_code":"BSCS","program_title":"BS Computer Science","level":"UNDERGRADUATE","valid_from":"2026-01-01","valid_until":"2030-12-31"})
 assert renewal.status_code==201,renewal.text
 pending=client.post("/api/v1/education/program-recognitions",headers=h("uni"),json={"campus_code":"MAIN","program_code":"BSCS","program_title":"BS Computer Science","level":"UNDERGRADUATE","valid_from":"2031-01-01","valid_until":"2035-12-31"})
 assert pending.status_code==409


def test_hec_can_suspend_and_reinstate_university_institution(client):
 institution(client,"SYN-UNI-1","Synthetic University","UNIVERSITY")
 suspended=client.post("/api/v1/education/institutions/SYN-UNI-1/status",headers=h("hec"),json={"action":"SUSPEND","reason":"Synthetic institutional compliance review"})
 assert suspended.status_code==200 and suspended.json()["recognition_status"]=="SUSPENDED"
 blocked=client.post("/api/v1/education/students",headers=h("uni"),json={"student_ref":"SYN-STU-0001","identity_subject_ref":"SYN-SUBJECT-0001","display_name":"Synthetic Student"})
 assert blocked.status_code==403
 assert client.post("/api/v1/education/institutions/SYN-UNI-1/status",headers=h("hec"),json={"action":"SUSPEND","reason":"Repeated suspension"}).status_code==409
 reinstated=client.post("/api/v1/education/institutions/SYN-UNI-1/status",headers=h("hec"),json={"action":"REINSTATE","reason":"Synthetic review closed"})
 assert reinstated.status_code==200 and reinstated.json()["recognition_status"]=="RECOGNIZED"
 assert client.post("/api/v1/education/students",headers=h("uni"),json={"student_ref":"SYN-STU-0001","identity_subject_ref":"SYN-SUBJECT-0001","display_name":"Synthetic Student"}).status_code==201
 assert client.post("/api/v1/education/institutions/SYN-SCHOOL-1/status",headers=h("hec"),json={"action":"SUSPEND","reason":"Wrong authority scope"}).status_code==404
 audit=client.get("/api/v1/education/audit",headers=h("admin")).json()
 assert any(item["action"]=="INSTITUTION_SUSPENDED" for item in audit)
 assert any(item["action"]=="INSTITUTION_REINSTATED" for item in audit)


def test_issuing_board_can_revoke_credential_and_public_status_updates(client):
 institution(client,"SYN-SCHOOL-1","Synthetic School","SCHOOL")
 institution(client,"SYN-BISE-1","Synthetic Board","BISE")
 student={"student_ref":"SYN-STU-0001","identity_subject_ref":"SYN-SUBJECT-0001","display_name":"Synthetic Student"}
 assert client.post("/api/v1/education/students",headers=h("school"),json=student).status_code==201
 enrollment=client.post("/api/v1/education/enrollments",headers=h("board"),json={"student_ref":student["student_ref"],"program":"BISE Matric Examination","level":"MATRIC","start_date":"2025-01-01"})
 credential=client.post("/api/v1/education/credentials",headers=h("board"),json={"enrollment_id":enrollment.json()["enrollment_id"],"credential_type":"MATRIC_CERTIFICATE","credential_number":"SYN-REVOKE-0001","title":"Matriculation Certificate","award_date":"2025-06-01","source_hash":"f"*64})
 cid=credential.json()["credential_id"]
 assert client.post(f"/api/v1/education/credentials/{cid}/verify",headers=h("board"),json={"decision":"VERIFIED","reason":"Synthetic issuer credential matched"}).status_code==200
 application=client.post("/api/v1/education/ibcc/applications",headers=h("student"),json={"credential_id":cid,"requested_equivalence":"SSC"})
 assert application.status_code==201
 aid=application.json()["application_id"]
 assert client.post(f"/api/v1/education/credentials/{cid}/revoke",headers=h("uni"),json={"reason":"Not issuer"}).status_code==403
 revoked=client.post(f"/api/v1/education/credentials/{cid}/revoke",headers=h("board"),json={"reason":"Synthetic source record correction required"})
 assert revoked.status_code==200 and revoked.json()["verification_status"]=="REVOKED"
 assert client.get(f"/api/v1/education/credentials/{cid}/public-verification",headers={"X-Road-Purpose":"Synthetic credential status check for a user-requested education workflow."}).json()["verification_status"]=="REVOKED"
 applications=client.get("/api/v1/education/ibcc/applications",headers=h("student")).json()
 assert next(item for item in applications if item["application_id"]==aid)["status"]=="CREDENTIAL_REVOKED"
 assert client.post(f"/api/v1/education/credentials/{cid}/verify",headers=h("board"),json={"decision":"VERIFIED","reason":"Attempt to restore revoked credential"}).status_code==409
 assert client.post(f"/api/v1/education/credentials/{cid}/revoke",headers=h("board"),json={"reason":"Repeated revocation"}).status_code==409
 assert client.post("/api/v1/education/ibcc/applications",headers=h("student"),json={"credential_id":cid,"requested_equivalence":"SSC"}).status_code==409
 audit=client.get("/api/v1/education/audit",headers=h("admin")).json()
 assert any(item["action"]=="CREDENTIAL_REVOKED" and item["resource_id"]==cid for item in audit)


def test_xroad_openapi_publishes_only_public_credential_verification(client):
 descriptor=client.get("/xroad/openapi.json")
 assert descriptor.status_code==200
 spec=descriptor.json()
 assert spec["openapi"]=="3.0.3"
 assert spec["servers"][0]["url"]=="https://education-xroad-ingress:8443"
 assert list(spec["paths"])==["/api/v1/education/credentials/{credential_id}/public-verification"]
 operation=spec["paths"]["/api/v1/education/credentials/{credential_id}/public-verification"]["get"]
 assert operation["operationId"]=="getPublicEducationCredentialVerification"
 assert "student_ref" not in json.dumps(spec)
 assert "Authorization" not in json.dumps(spec)


def test_hec_portal_is_served_and_requires_hec_role_for_data(client):
 portal=client.get("/hec/")
 assert portal.status_code==200
 assert "Higher Education Commission" in portal.text
 assert client.get("/api/v1/education/hec/institutions",headers=h("student")).status_code==403
 assert client.get("/api/v1/education/hec/credentials",headers=h("student")).status_code==403
 assert client.get("/api/v1/education/hec/audit",headers=h("student")).status_code==403
 institution(client,"SYN-UNI-1","Synthetic University","UNIVERSITY")
 listed=client.get("/api/v1/education/hec/institutions",headers=h("hec"))
 assert listed.status_code==200
 assert listed.json()==[{"institution_id":"SYN-UNI-1","name":"Synthetic University","province":"","recognition_status":"RECOGNIZED","data_classification":"SYNTHETIC"}]
 audit=client.get("/api/v1/education/hec/audit",headers=h("hec"))
 assert audit.status_code==200 and isinstance(audit.json(),list)


def test_only_issuer_verifies_source_records_and_ibcc_attests_separately(client):
 institution(client,"SYN-SCHOOL-1","Synthetic School","SCHOOL")
 institution(client,"SYN-BISE-1","Synthetic Board","BISE")
 student={"student_ref":"SYN-STU-0001","identity_subject_ref":"SYN-SUBJECT-0001","display_name":"Synthetic Student"}
 assert client.post("/api/v1/education/students",headers=h("school"),json=student).status_code==201
 board=client.post("/api/v1/education/enrollments",headers=h("board"),json={"student_ref":student["student_ref"],"program":"BISE Matric Examination","level":"MATRIC","start_date":"2025-01-01"})
 cert=client.post("/api/v1/education/credentials",headers=h("board"),json={"enrollment_id":board.json()["enrollment_id"],"credential_type":"MATRIC_CERTIFICATE","credential_number":"SYN-BOUNDARY-0001","title":"Matriculation Certificate","award_date":"2025-06-01","source_hash":"f"*64})
 cid=cert.json()["credential_id"]
 denied=client.post(f"/api/v1/education/credentials/{cid}/verify",headers=h("ibcc"),json={"decision":"VERIFIED","reason":"Not the issuer"})
 assert denied.status_code==403
 assert client.post("/api/v1/education/ibcc/attestations",headers=h("student"),json={"credential_id":cid}).status_code==409
 verified=client.post(f"/api/v1/education/credentials/{cid}/verify",headers=h("board"),json={"decision":"VERIFIED","reason":"Matched to board register"})
 assert verified.status_code==200
 case=client.post("/api/v1/education/ibcc/attestations",headers=h("student"),json={"credential_id":cid,"purpose":"Employment"})
 assert case.status_code==201,case.text
 case_id=case.json()["case_id"]
 assert client.get("/api/v1/education/ibcc/attestations",headers=h("ibcc")).status_code==200
 decision=client.post(f"/api/v1/education/ibcc/attestations/{case_id}/decision",headers=h("ibcc"),json={"decision":"APPROVED","reason":"Synthetic attestation criteria met"})
 assert decision.status_code==200 and decision.json()["status"]=="APPROVED"
 assert client.post(f"/api/v1/education/ibcc/attestations/{case_id}/decision",headers=h("ibcc"),json={"decision":"REJECTED","reason":"Duplicate decision"}).status_code==409


def test_hec_attestation_is_separate_from_university_source_verification(client):
 institution(client,"SYN-UNI-1","Synthetic University","UNIVERSITY")
 approve_university_program(client)
 assert client.post("/api/v1/education/students",headers=h("uni"),json={"student_ref":"SYN-STU-0001","identity_subject_ref":"SYN-SUBJECT-0001","display_name":"Synthetic Student"}).status_code==201
 enrollment=client.post("/api/v1/education/enrollments",headers=h("uni"),json={"student_ref":"SYN-STU-0001","program":"BS Computer Science","level":"UNDERGRADUATE","start_date":"2026-09-01","campus_code":"MAIN"})
 eid=enrollment.json()["enrollment_id"]
 for i in range(8):
  client.post(f"/api/v1/education/enrollments/{eid}/semesters",headers=h("uni"),json={"academic_period":f"{2026+i//2}-{'FALL' if i%2==0 else 'SPRING'}","credits_attempted":15,"credits_earned":15,"gpa":3.5})
 client.post(f"/api/v1/education/enrollments/{eid}/graduation-assessment",headers=h("uni"),json={"minimum_credits":120,"minimum_gpa":2.0})
 degree=client.post("/api/v1/education/credentials",headers=h("uni"),json={"enrollment_id":eid,"credential_type":"DEGREE","credential_number":"SYN-HEC-ATTEST-1","title":"BS Computer Science","award_date":"2030-06-01","source_hash":"e"*64})
 cid=degree.json()["credential_id"]
 assert client.post(f"/api/v1/education/credentials/{cid}/verify",headers=h("hec"),json={"decision":"VERIFIED","reason":"Wrong authority"}).status_code==403
 assert client.post("/api/v1/education/hec/attestations",headers=h("student"),json={"credential_id":cid}).status_code==409
 assert client.post(f"/api/v1/education/credentials/{cid}/verify",headers=h("uni"),json={"decision":"VERIFIED","reason":"Matched to university record"}).status_code==200
 case=client.post("/api/v1/education/hec/attestations",headers=h("student"),json={"credential_id":cid,"purpose":"Employment"})
 assert case.status_code==201,case.text
 decision=client.post(f"/api/v1/education/hec/attestations/{case.json()['case_id']}/decision",headers=h("hec"),json={"decision":"APPROVED","reason":"Synthetic HEC attestation review completed"})
 assert decision.status_code==200 and decision.json()["status"]=="APPROVED"


def test_balochistan_deo_is_limited_to_assigned_district(client):
 for iid,name,kind in [
  ("SYN-DEO-QUETTA","Synthetic Quetta DEO","DISTRICT_EDUCATION_OFFICE"),
  ("SYN-SCHOOL-QTA","Synthetic Quetta Government School","SCHOOL"),
  ("SYN-SCHOOL-KHZ","Synthetic Khuzdar Government School","SCHOOL"),
 ]:
  r=client.post("/api/v1/education/institutions",headers=h("admin"),json={"institution_id":iid,"name":name,"institution_type":kind,"province":"Balochistan","recognition_status":"RECOGNIZED"})
  assert r.status_code==201,r.text
 for iid,district,division in [
  ("SYN-DEO-QUETTA","Quetta","Quetta"),
  ("SYN-SCHOOL-QTA","Quetta","Quetta"),
  ("SYN-SCHOOL-KHZ","Khuzdar","Kalat"),
 ]:
  r=client.post("/api/v1/education/institution-scopes",headers=h("admin"),json={"institution_id":iid,"division":division,"district":district})
  assert r.status_code==200,r.text
 schools=client.get("/api/v1/education/deo/balochistan/schools",headers=h("deo"))
 assert schools.status_code==200
 assert [row["institution_id"] for row in schools.json()]==["SYN-SCHOOL-QTA"]
 allowed=client.post("/api/v1/education/staff-accounts/school",headers=h("deo"),json={"actor_id":"quettaschool-registrar","institution_id":"SYN-SCHOOL-QTA"})
 assert allowed.status_code==201,allowed.text
 denied=client.post("/api/v1/education/staff-accounts/school",headers=h("deo"),json={"actor_id":"khuzdarschool-registrar","institution_id":"SYN-SCHOOL-KHZ"})
 assert denied.status_code==403
 assert client.get("/api/v1/education/deo/balochistan/schools",headers=h("school")).status_code==403


def test_private_school_is_not_in_directorate_or_deo_school_scope(client):
 for iid,name,kind in [
  ("SYN-DEO-QUETTA","Synthetic Quetta DEO","DISTRICT_EDUCATION_OFFICE"),
  ("SYN-PUBLIC-QTA","Synthetic Government School","SCHOOL"),
  ("SYN-PRIVATE-QTA","Synthetic Private School","PRIVATE_SCHOOL"),
 ]:
  r=client.post("/api/v1/education/institutions",headers=h("admin"),json={"institution_id":iid,"name":name,"institution_type":kind,"province":"Balochistan","recognition_status":"RECOGNIZED"})
  assert r.status_code==201,r.text
 for iid in ["SYN-DEO-QUETTA","SYN-PUBLIC-QTA"]:
  assert client.post("/api/v1/education/institution-scopes",headers=h("admin"),json={"institution_id":iid,"division":"Quetta","district":"Quetta"}).status_code==200
 directorate=client.get("/api/v1/education/directorate/balochistan/schools",headers=h("admin"))
 assert directorate.status_code==403
 deo=client.get("/api/v1/education/deo/balochistan/schools",headers=h("deo"))
 assert deo.status_code==200
 assert [row["institution_id"] for row in deo.json()]==["SYN-PUBLIC-QTA"]
 denied=client.post("/api/v1/education/staff-accounts/school",headers=h("deo"),json={"actor_id":"private-school-user","institution_id":"SYN-PRIVATE-QTA"})
 assert denied.status_code==404


def test_bbte_issues_own_technical_diplomas_and_ibcc_attests_separately(client):
 institution(client,"SYN-SCHOOL-1","Synthetic School","SCHOOL")
 institution(client,"SYN-BISE-1","Synthetic BISE","BISE")
 institution(client,"SYN-BBTE-1","Synthetic BBTE Quetta","BBTE")
 student={"student_ref":"SYN-STU-BBTE-1","identity_subject_ref":"SYN-SUBJECT-BBTE-1","display_name":"Synthetic Technical Student"}
 assert client.post("/api/v1/education/students",headers=h("school"),json=student).status_code==201

 dae=client.post("/api/v1/education/enrollments",headers=h("bbte"),json={
  "student_ref":student["student_ref"],"program":"Diploma of Associate Engineering","level":"DAE","start_date":"2023-09-01"
 })
 assert dae.status_code==201,dae.text
 diploma=client.post("/api/v1/education/credentials",headers=h("bbte"),json={
  "enrollment_id":dae.json()["enrollment_id"],"credential_type":"DAE_DIPLOMA",
  "credential_number":"SYN-BBTE-DAE-0001","title":"Diploma of Associate Engineering",
  "award_date":"2026-06-01","result_summary":"Pass","source_hash":"d"*64
 })
 assert diploma.status_code==201,diploma.text
 credential_id=diploma.json()["credential_id"]

 # BISE must not verify another board's source record.
 wrong_issuer=client.post(f"/api/v1/education/credentials/{credential_id}/verify",headers=h("board"),
  json={"decision":"VERIFIED","reason":"Wrong issuing board"})
 assert wrong_issuer.status_code==403

 verified=client.post(f"/api/v1/education/credentials/{credential_id}/verify",headers=h("bbte"),
  json={"decision":"VERIFIED","reason":"Synthetic BBTE source register matched"})
 assert verified.status_code==200,verified.text

 # IBCC receives a separate attestation case only after BBTE verifies the diploma.
 case=client.post("/api/v1/education/ibcc/attestations",headers=h("student_bbte"),
  json={"credential_id":credential_id,"purpose":"Synthetic technical diploma attestation"})
 assert case.status_code==201,case.text
 technical_queue=client.get("/api/v1/education/ibcc/technical-credentials",headers=h("ibcc"))
 assert technical_queue.status_code==200
 assert any(row["credential_id"]==credential_id for row in technical_queue.json())
 board_enrollments=client.get("/api/v1/education/board/enrollments",headers=h("bbte"))
 assert board_enrollments.status_code==200
 assert any(row["enrollment_id"]==dae.json()["enrollment_id"] for row in board_enrollments.json())
 board_credentials=client.get("/api/v1/education/board/credentials",headers=h("bbte"))
 assert board_credentials.status_code==200
 assert any(row["credential_id"]==credential_id for row in board_credentials.json())

 # The pilot intentionally does not infer IBCC equivalence for BBTE diplomas.
 equivalence=client.post("/api/v1/education/ibcc/applications",headers=h("student_bbte"),
  json={"credential_id":credential_id,"requested_equivalence":"HSSC","purpose":"Synthetic test"})
 assert equivalence.status_code==422

 # A BBTE issuer cannot create a BISE Matric credential.
 wrong_type=client.post("/api/v1/education/credentials",headers=h("bbte"),json={
  "enrollment_id":dae.json()["enrollment_id"],"credential_type":"MATRIC_CERTIFICATE",
  "credential_number":"SYN-BBTE-MATRIC-0001","title":"Matric Certificate",
  "award_date":"2026-06-01","source_hash":"e"*64
 })
 assert wrong_type.status_code==403


def test_fbise_school_affiliation_issuer_verification_and_ibcc_attestation(client):
 institution(client,"SYN-SCHOOL-1","Synthetic Federal School","SCHOOL")
 institution(client,"SYN-FBISE-1","Synthetic FBISE","FBISE")
 student={"student_ref":"SYN-STU-FBISE-1","identity_subject_ref":"SYN-SUBJECT-FBISE-1","display_name":"Synthetic Federal Board Student"}
 assert client.post("/api/v1/education/students",headers=h("school"),json=student).status_code==201
 affiliation=client.post("/api/v1/education/institution-affiliations",headers=h("admin"),
  json={"institution_id":"SYN-SCHOOL-1","board_institution_id":"SYN-FBISE-1"})
 assert affiliation.status_code==201,affiliation.text
 own_affiliations=client.get("/api/v1/education/institution-affiliations",headers=h("school"))
 assert own_affiliations.status_code==200 and own_affiliations.json()[0]["board_type"]=="FBISE"
 enrollment=client.post("/api/v1/education/enrollments",headers=h("fbise"),json={
  "student_ref":student["student_ref"],"program":"FBISE SSC Examination","level":"MATRIC","start_date":"2026-01-01"})
 assert enrollment.status_code==201,enrollment.text
 credential=client.post("/api/v1/education/credentials",headers=h("fbise"),json={
  "enrollment_id":enrollment.json()["enrollment_id"],"credential_type":"MATRIC_CERTIFICATE",
  "credential_number":"SYN-FBISE-SSC-0001","title":"FBISE SSC Certificate",
  "award_date":"2026-06-01","source_hash":"f"*64})
 assert credential.status_code==201,credential.text
 verified=client.post(f"/api/v1/education/credentials/{credential.json()['credential_id']}/verify",headers=h("fbise"),
  json={"decision":"VERIFIED","reason":"Synthetic FBISE examination register matched"})
 assert verified.status_code==200,verified.text
 case=client.post("/api/v1/education/ibcc/attestations",headers=h("student_fbise"),
  json={"credential_id":credential.json()["credential_id"],"purpose":"Synthetic FBISE certificate attestation"})
 assert case.status_code==201,case.text
 ibcc_queue=client.get("/api/v1/education/ibcc/credentials",headers=h("ibcc"))
 assert ibcc_queue.status_code==200 and any(x["credential_id"]==credential.json()["credential_id"] for x in ibcc_queue.json())
 # FBISE cannot enroll a student who is not linked to an affiliated school.
 institution(client,"SYN-SCHOOL-2","Synthetic Unaffiliated School","SCHOOL")
 other={"student_ref":"SYN-STU-UNAFFILIATED-1","identity_subject_ref":"SYN-SUBJECT-UNAFFILIATED-1","display_name":"Synthetic Unaffiliated Student"}
 assert client.post("/api/v1/education/students",headers=h("school_unaffiliated"),json=other).status_code==201
 denied=client.post("/api/v1/education/enrollments",headers=h("fbise"),json={
  "student_ref":other["student_ref"],"program":"FBISE SSC Examination","level":"MATRIC","start_date":"2026-01-01"})
 assert denied.status_code==403


def test_federal_board_and_madrasa_workspaces_are_served(client):
 assert client.get("/board/").status_code==200
 assert "Wifaq ul Madaris" in client.get("/board/").text
 assert client.get("/madrasa/").status_code==200
 assert "MADRASA_REGISTRAR" in client.get("/madrasa/").text
 assert client.get("/school/").status_code==200


def test_wifaq_madrasa_qualification_ibcc_attestation_and_equivalence(client):
 institution(client,"SYN-MADRASA-1","Synthetic Madrasa","MADRASA")
 institution(client,"SYN-WIFAQ-1","Synthetic Wifaq ul Madaris","WIFAQ_UL_MADARIS")
 student={"student_ref":"SYN-STU-MADRASA-1","identity_subject_ref":"SYN-SUBJECT-MADRASA-1","display_name":"Synthetic Madrasa Student"}
 assert client.post("/api/v1/education/students",headers=h("madrasa"),json=student).status_code==201
 study_enrollment=client.post("/api/v1/education/enrollments",headers=h("madrasa"),json={
  "student_ref":student["student_ref"],"program":"Dars-e-Nizami study record","level":"SANVIA_AAMA","start_date":"2022-09-01"})
 assert study_enrollment.status_code==201,study_enrollment.text
 affiliation=client.post("/api/v1/education/institution-affiliations",headers=h("admin"),
  json={"institution_id":"SYN-MADRASA-1","board_institution_id":"SYN-WIFAQ-1"})
 assert affiliation.status_code==201,affiliation.text
 own_affiliations=client.get("/api/v1/education/institution-affiliations",headers=h("madrasa"))
 assert own_affiliations.status_code==200 and own_affiliations.json()[0]["board_type"]=="WIFAQ_UL_MADARIS"
 madrasa_students=client.get("/api/v1/education/madrasa/students",headers=h("madrasa"))
 assert madrasa_students.status_code==200 and any(x["student_ref"]==student["student_ref"] for x in madrasa_students.json())

 enrollment=client.post("/api/v1/education/enrollments",headers=h("wifaq"),json={
  "student_ref":student["student_ref"],"program":"Shahadat us Sanwia Aama","level":"SANVIA_AAMA","start_date":"2022-09-01"})
 assert enrollment.status_code==201,enrollment.text
 madrasa_enrollments=client.get("/api/v1/education/madrasa/enrollments",headers=h("madrasa"))
 assert madrasa_enrollments.status_code==200 and len(madrasa_enrollments.json())==1
 wrong_type=client.post("/api/v1/education/credentials",headers=h("wifaq"),json={
  "enrollment_id":enrollment.json()["enrollment_id"],"credential_type":"SANVIA_KHASA_CERTIFICATE",
  "credential_number":"SYN-WIFAQ-WRONG-0001","title":"Wrong Khasa sanad",
  "award_date":"2026-06-01","source_hash":"b"*64})
 assert wrong_type.status_code==403
 credential=client.post("/api/v1/education/credentials",headers=h("wifaq"),json={
  "enrollment_id":enrollment.json()["enrollment_id"],"credential_type":"SANVIA_AAMA_CERTIFICATE",
  "credential_number":"SYN-WIFAQ-AAMA-0001","title":"Shahadat us Sanwia Aama",
  "award_date":"2026-06-01","source_hash":"a"*64})
 assert credential.status_code==201,credential.text
 verified=client.post(f"/api/v1/education/credentials/{credential.json()['credential_id']}/verify",headers=h("wifaq"),
  json={"decision":"VERIFIED","reason":"Synthetic Wifaq sanad register matched"})
 assert verified.status_code==200,verified.text
 case=client.post("/api/v1/education/ibcc/attestations",headers=h("student_madrasa"),
  json={"credential_id":credential.json()["credential_id"],"purpose":"Synthetic Wifaq sanad attestation"})
 assert case.status_code==201,case.text
 queue=client.get("/api/v1/education/ibcc/madaris-credentials",headers=h("ibcc"))
 assert queue.status_code==200 and any(x["credential_id"]==credential.json()["credential_id"] for x in queue.json())
 missing=client.post("/api/v1/education/ibcc/applications",headers=h("student_madrasa"),json={
  "credential_id":credential.json()["credential_id"],"requested_equivalence":"SSC"})
 assert missing.status_code==422
 application=client.post("/api/v1/education/ibcc/applications",headers=h("student_madrasa"),json={
  "credential_id":credential.json()["credential_id"],"requested_equivalence":"SSC",
  "additional_subjects_passed":["Urdu","English","Pakistan Studies"]})
 assert application.status_code==201,application.text
 own_applications=client.get("/api/v1/education/ibcc/applications",headers=h("student_madrasa"))
 assert own_applications.status_code==200
 assert own_applications.json()[0]["additional_subjects_passed"]==["ENGLISH","PAKISTAN_STUDIES","URDU"]
 # Wifaq's Aama credential is not allowed to be submitted as HSSC equivalence.
 wrong_equivalence=client.post("/api/v1/education/ibcc/applications",headers=h("student_madrasa"),json={
  "credential_id":credential.json()["credential_id"],"requested_equivalence":"HSSC",
  "additional_subjects_passed":["Urdu","English","Pakistan Studies"]})
 assert wrong_equivalence.status_code==422

 khasa_student={"student_ref":"SYN-STU-MADRASA-KHASA-1","identity_subject_ref":"SYN-SUBJECT-MADRASA-KHASA-1","display_name":"Synthetic Khasa Student"}
 assert client.post("/api/v1/education/students",headers=h("madrasa"),json=khasa_student).status_code==201
 khasa_enrollment=client.post("/api/v1/education/enrollments",headers=h("wifaq"),json={
  "student_ref":khasa_student["student_ref"],"program":"Shahadat us Sanwia Khasa","level":"SANVIA_KHASA","start_date":"2022-09-01"})
 assert khasa_enrollment.status_code==201,khasa_enrollment.text
 khasa_credential=client.post("/api/v1/education/credentials",headers=h("wifaq"),json={
  "enrollment_id":khasa_enrollment.json()["enrollment_id"],"credential_type":"SANVIA_KHASA_CERTIFICATE",
  "credential_number":"SYN-WIFAQ-KHASA-0001","title":"Shahadat us Sanwia Khasa",
  "award_date":"2026-06-01","source_hash":"c"*64})
 assert khasa_credential.status_code==201,khasa_credential.text
 assert client.post(f"/api/v1/education/credentials/{khasa_credential.json()['credential_id']}/verify",headers=h("wifaq"),
  json={"decision":"VERIFIED","reason":"Synthetic Wifaq Khasa register matched"}).status_code==200
 khasa_missing=client.post("/api/v1/education/ibcc/applications",headers=h("student_madrasa_khasa"),json={
  "credential_id":khasa_credential.json()["credential_id"],"requested_equivalence":"HSSC",
  "additional_subjects_passed":["Urdu","English","Arabic"]})
 assert khasa_missing.status_code==422
 khasa_application=client.post("/api/v1/education/ibcc/applications",headers=h("student_madrasa_khasa"),json={
  "credential_id":khasa_credential.json()["credential_id"],"requested_equivalence":"HSSC",
  "additional_subjects_passed":["Urdu","English","Arabic","History"]})
 assert khasa_application.status_code==201,khasa_application.text


def test_hec_deeni_alia_equivalence_requires_ibcc_and_bachelor_subjects(client):
 institution(client,"SYN-MADRASA-1","Synthetic Madrasa","MADRASA")
 institution(client,"SYN-WIFAQ-1","Wafaq-ul-Madaris Al-Arabia, Multan","WIFAQ_UL_MADARIS")
 student={"student_ref":"SYN-STU-MADRASA-ALIA-1","identity_subject_ref":"SYN-SUBJECT-MADRASA-ALIA-1","display_name":"Synthetic Alia Applicant"}
 assert client.post("/api/v1/education/students",headers=h("madrasa"),json=student).status_code==201
 assert client.post("/api/v1/education/institution-affiliations",headers=h("admin"),
  json={"institution_id":"SYN-MADRASA-1","board_institution_id":"SYN-WIFAQ-1"}).status_code==201

 def issue(level, credential_type, number, award_date):
  enrol=client.post("/api/v1/education/enrollments",headers=h("wifaq"),json={
   "student_ref":student["student_ref"],"program":level,"level":level,"start_date":"2015-01-01"})
  assert enrol.status_code==201,enrol.text
  cred=client.post("/api/v1/education/credentials",headers=h("wifaq"),json={
   "enrollment_id":enrol.json()["enrollment_id"],"credential_type":credential_type,
   "credential_number":number,"title":level,"award_date":award_date,"source_hash":(number[-1].lower()*64)})
  assert cred.status_code==201,cred.text
  verified=client.post(f"/api/v1/education/credentials/{cred.json()['credential_id']}/verify",headers=h("wifaq"),
   json={"decision":"VERIFIED","reason":"Synthetic Wifaq register matched"})
  assert verified.status_code==200,verified.text
  return cred.json()["credential_id"]

 aama=issue("SANVIA_AAMA","SANVIA_AAMA_CERTIFICATE","SYN-HEC-AAMA-1","2017-01-01")
 khasa=issue("SANVIA_KHASA","SANVIA_KHASA_CERTIFICATE","SYN-HEC-KHASA-1","2019-01-01")
 alia=issue("SHAHADAT_UL_ALIA","SHAHADAT_UL_ALIA_CERTIFICATE","SYN-HEC-ALIA-1","2021-01-01")
 aama_app=client.post("/api/v1/education/ibcc/applications",headers=h("student_madrasa_alia"),json={
  "credential_id":aama,"requested_equivalence":"SSC","additional_subjects_passed":["Urdu","English","Pakistan Studies"]})
 assert aama_app.status_code==201,aama_app.text
 khasa_app=client.post("/api/v1/education/ibcc/applications",headers=h("student_madrasa_alia"),json={
  "credential_id":khasa,"requested_equivalence":"HSSC","additional_subjects_passed":["Urdu","English","Arabic","History"]})
 assert khasa_app.status_code==201,khasa_app.text
 for app in (aama_app.json(),khasa_app.json()):
  decision=client.post(f"/api/v1/education/ibcc/applications/{app['application_id']}/decision",headers=h("ibcc"),
   json={"decision":"APPROVED","reason":"Synthetic IBCC equivalence review passed"})
  assert decision.status_code==200,decision.text

 base={
  "credential_id":alia,"mode_of_study":"DARS_E_NIZAMI","e02_verified_by_nazim":True,
  "identity_details_match":True,"sanad_copies_verified":True,"kashful_darajat_verified":True,
  "yearwise_kashful_darajat_verified":True,"originals_submitted_by_courier":True,
  "ibcc_aama_application_id":aama_app.json()["application_id"],
  "ibcc_khasa_application_id":khasa_app.json()["application_id"],
  "bachelor_english_passed":True,"bachelor_pakistan_studies_passed":True,
  "sanad_periods":[
   {"sanad":"SANVIA_AAMA","start_date":"2015-01-01","end_date":"2017-01-01"},
   {"sanad":"SANVIA_KHASA","start_date":"2017-01-01","end_date":"2019-01-01"},
   {"sanad":"SHAHADAT_UL_ALIA","start_date":"2019-01-01","end_date":"2021-01-01"}]}
 missing_subject=client.post("/api/v1/education/hec/deeni-equivalence",headers=h("student_madrasa_alia"),
  json={**base,"bachelor_pakistan_studies_passed":False})
 assert missing_subject.status_code==422
 application=client.post("/api/v1/education/hec/deeni-equivalence",headers=h("student_madrasa_alia"),json=base)
 assert application.status_code==201,application.text
 assert application.json()["equivalent_to"]=="Bachelor (Pass), 14 years of schooling" and application.json()["published_fee_pkr"]==2000
 own=client.get("/api/v1/education/hec/deeni-equivalence",headers=h("student_madrasa_alia"))
 assert own.status_code==200 and own.json()[0]["sanad_type"]=="SHAHADAT_UL_ALIA"
 assert client.get("/api/v1/education/hec/deeni-equivalence",headers=h("hec")).json()[0]["application_id"]==application.json()["application_id"]
 decision=client.post(f"/api/v1/education/hec/deeni-equivalence/{application.json()['application_id']}/decision",
  headers=h("hec"),json={"decision":"APPROVED","reason":"Synthetic HEC documentary review passed"})
 assert decision.status_code==200 and decision.json()["status"]=="APPROVED"


def test_hec_deeni_almiya_requires_ibcc_attestation_and_two_year_gaps(client):
 institution(client,"SYN-MADRASA-1","Synthetic Madrasa","MADRASA")
 institution(client,"SYN-WIFAQ-1","Wafaq-ul-Madaris Al-Arabia, Multan","WIFAQ_UL_MADARIS")
 student={"student_ref":"SYN-STU-MADRASA-ALMIYA-1","identity_subject_ref":"SYN-SUBJECT-MADRASA-ALMIYA-1","display_name":"Synthetic Almiya Applicant"}
 assert client.post("/api/v1/education/students",headers=h("madrasa"),json=student).status_code==201
 assert client.post("/api/v1/education/institution-affiliations",headers=h("admin"),
  json={"institution_id":"SYN-MADRASA-1","board_institution_id":"SYN-WIFAQ-1"}).status_code==201

 def issue(level, credential_type, number, award_date):
  enrol=client.post("/api/v1/education/enrollments",headers=h("wifaq"),json={
   "student_ref":student["student_ref"],"program":level,"level":level,"start_date":"2000-01-01"})
  assert enrol.status_code==201,enrol.text
  cred=client.post("/api/v1/education/credentials",headers=h("wifaq"),json={
   "enrollment_id":enrol.json()["enrollment_id"],"credential_type":credential_type,
   "credential_number":number,"title":level,"award_date":award_date,"source_hash":(number[-1].lower()*64)})
  assert cred.status_code==201,cred.text
  verified=client.post(f"/api/v1/education/credentials/{cred.json()['credential_id']}/verify",headers=h("wifaq"),
   json={"decision":"VERIFIED","reason":"Synthetic Wifaq register matched"})
  assert verified.status_code==200,verified.text
  return cred.json()["credential_id"]

 aama=issue("SANVIA_AAMA","SANVIA_AAMA_CERTIFICATE","SYN-HEC-ALMIYA-AAMA-1","2002-01-01")
 khasa=issue("SANVIA_KHASA","SANVIA_KHASA_CERTIFICATE","SYN-HEC-ALMIYA-KHASA-1","2006-01-01")
 issue("SHAHADAT_UL_ALIA","SHAHADAT_UL_ALIA_CERTIFICATE","SYN-HEC-ALMIYA-ALIA-1","2010-01-01")
 almiya=issue("SHAHADAT_UL_ALAMIA","SHAHADAT_UL_ALAMIA_CERTIFICATE","SYN-HEC-ALMIYA-FINAL-1","2014-01-01")
 cases=[]
 for credential_id in (aama,khasa):
  submitted=client.post("/api/v1/education/ibcc/attestations",headers=h("student_madrasa_almiya"),
   json={"credential_id":credential_id,"purpose":"Synthetic HEC prerequisite sanad verification"})
  assert submitted.status_code==201,submitted.text
  case=submitted.json()
  decision=client.post(f"/api/v1/education/ibcc/attestations/{case['case_id']}/decision",headers=h("ibcc"),
   json={"decision":"APPROVED","reason":"Synthetic IBCC sanad verification passed"})
  assert decision.status_code==200,decision.text
  cases.append(case["case_id"])

 payload={
  "credential_id":almiya,"mode_of_study":"DARS_E_NIZAMI","e02_verified_by_nazim":True,
  "identity_details_match":True,"sanad_copies_verified":True,"kashful_darajat_verified":True,
  "yearwise_kashful_darajat_verified":True,"gazette_notification_verified":True,
  "originals_submitted_by_courier":True,"ibcc_aama_attestation_case_id":cases[0],
  "ibcc_khasa_attestation_case_id":cases[1],
  "sanad_periods":[
   {"sanad":"SANVIA_AAMA","start_date":"2000-01-01","end_date":"2002-01-01"},
   {"sanad":"SANVIA_KHASA","start_date":"2004-01-01","end_date":"2006-01-01"},
   {"sanad":"SHAHADAT_UL_ALIA","start_date":"2008-01-01","end_date":"2010-01-01"},
   {"sanad":"SHAHADAT_UL_ALAMIA","start_date":"2012-01-01","end_date":"2014-01-01"}]}
 short_gap={**payload,"sanad_periods":[dict(x) for x in payload["sanad_periods"]]}
 short_gap["sanad_periods"][1]["start_date"]="2002-01-02"
 rejected=client.post("/api/v1/education/hec/deeni-equivalence",headers=h("student_madrasa_almiya"),json=short_gap)
 assert rejected.status_code==422
 application=client.post("/api/v1/education/hec/deeni-equivalence",headers=h("student_madrasa_almiya"),json=payload)
 assert application.status_code==201,application.text
 assert application.json()["sanad_type"]=="SHAHADAT_UL_ALAMIA"
 assert application.json()["equivalent_to"]=="MA Arabic/Islamic Studies, 16 years of education"
 decision=client.post(f"/api/v1/education/hec/deeni-equivalence/{application.json()['application_id']}/decision",
  headers=h("hec"),json={"decision":"APPROVED","reason":"Synthetic Almiya documentary review passed"})
 assert decision.status_code==200,decision.text
 revoked=client.post(f"/api/v1/education/credentials/{aama}/revoke",headers=h("wifaq"),
  json={"reason":"Synthetic Aama sanad withdrawn by issuer"})
 assert revoked.status_code==200,revoked.text
 own=client.get("/api/v1/education/hec/deeni-equivalence",headers=h("student_madrasa_almiya"))
 assert own.status_code==200 and own.json()[0]["status"]=="PREREQUISITE_REVOKED"


def test_student_portal_uses_oidc_sign_in_not_api_keys(client):
 response=client.get("/student/")
 assert response.status_code==200
 assert "Continue with secure sign in" in response.text
 assert "Student API key" not in response.text
 assert "studentDemoKey" not in response.text

def test_student_self_service_is_scoped_to_authenticated_student_reference(client):
 institution(client,"SYN-SCHOOL-1","Synthetic School","SCHOOL")
 created=client.post("/api/v1/education/students",headers=h("school"),json={
  "student_ref":"SYN-STU-0001","identity_subject_ref":"SYN-SUBJECT-0001","display_name":"Synthetic Student"})
 assert created.status_code==201,created.text
 own=client.get("/api/v1/education/student/me",headers=h("student"))
 assert own.status_code==200
 assert own.json()["student_ref"]=="SYN-STU-0001"
 assert own.json()["display_name"]=="Synthetic Student"
 other=client.get("/api/v1/education/student/me",headers=h("student_fbise"))
 assert other.status_code==404
