"""Council-authorised offline CSV migration for the PEC development register.

Run only against a verified council export after signed reconciliation and approval.
"""
import argparse, csv, hashlib, json, os, sqlite3, uuid
from datetime import datetime, timezone
from pathlib import Path

ALLOWED_CATEGORIES={"REGISTERED_ENGINEER","PROFESSIONAL_ENGINEER"}
ALLOWED_STATUSES={"ACTIVE","EXPIRED","SUSPENDED","CANCELLED"}
def now(): return datetime.now(timezone.utc).isoformat()
def main():
 p=argparse.ArgumentParser()
 p.add_argument("csv_file")
 p.add_argument("--source-batch",required=True)
 p.add_argument("--confirm-council-authorized",action="store_true")
 a=p.parse_args()
 if not a.confirm_council_authorized:
  raise SystemExit("Refusing import: pass --confirm-council-authorized after council sign-off.")
 path=Path(a.csv_file)
 raw=path.read_bytes()
 digest=hashlib.sha256(raw).hexdigest()
 rows=list(csv.DictReader(raw.decode("utf-8-sig").splitlines()))
 required={"registration_no","full_name","qualification","institution","category","status","valid_until","graduation_year"}
 if not rows or not required.issubset(rows[0]): raise SystemExit("CSV is empty or missing required columns: "+", ".join(sorted(required)))
 seen=set()
 for n,row in enumerate(rows,2):
  row["registration_no"]=row["registration_no"].strip().upper()
  row["category"]=row["category"].strip().upper()
  row["status"]=row["status"].strip().upper()
  for field in ("registration_no","full_name","qualification","institution"):
   if not row[field].strip(): raise SystemExit(f"Row {n}: {field} is required")
  try: row["graduation_year"]=int(row["graduation_year"])\n  except ValueError: raise SystemExit(f"Row {n}: graduation_year must be a year")\n  if not 1950 <= row["graduation_year"] <= 2100: raise SystemExit(f"Row {n}: graduation_year is outside the accepted range")\n  if row["category"] not in ALLOWED_CATEGORIES: raise SystemExit(f"Row {n}: invalid category")
  if row["status"] not in ALLOWED_STATUSES: raise SystemExit(f"Row {n}: invalid status")
  if row["registration_no"] in seen: raise SystemExit(f"Duplicate registration number in CSV: {row['registration_no']}")
  seen.add(row["registration_no"])
 db_path=os.getenv("DB_PATH",str(Path(__file__).resolve().parents[1]/"pec.sqlite3"))
 con=sqlite3.connect(db_path,timeout=30)
 try:
  con.execute("PRAGMA foreign_keys=ON")
  con.execute("BEGIN IMMEDIATE")
  for row in rows:
   if con.execute("SELECT 1 FROM register WHERE registration_no=?",(row["registration_no"],)).fetchone():
    raise SystemExit("Existing registration number conflict: "+row["registration_no"])
  stamp=now()
  for row in rows:
   aid="MIGRATED-"+uuid.uuid4().hex
   details=json.dumps({"migration_batch":a.source_batch,"source_sha256":digest,"import_mode":"COUNCIL_AUTHORISED_CSV"},sort_keys=True)
   con.execute("INSERT INTO applications(id,full_name,email,qualification,institution,graduation_year,category,details,evidence_refs,status,submitted_at,updated_at) VALUES(?,?,?,?,?,?,?,?,?,?,?,?)",(aid,row["full_name"],"legacy-import@invalid",row["qualification"],row["institution"],row["graduation_year"],row["category"],details,"","MIGRATED",stamp,stamp))
   con.execute("INSERT INTO register(registration_no,application_id,full_name,qualification,institution,category,status,issued_at,valid_until) VALUES(?,?,?,?,?,?,?,?,?)",(row["registration_no"],aid,row["full_name"],row["qualification"],row["institution"],row["category"],row["status"],stamp,row["valid_until"].strip() or None))
   con.execute("INSERT INTO audit(actor,action,application_id,detail,created_at) VALUES(?,?,?,?,?)",("COUNCIL_MIGRATION","LEGACY_REGISTER_IMPORT",aid,json.dumps({"batch":a.source_batch,"source_sha256":digest}),stamp))
  con.commit()
 except Exception:
  con.rollback()
  raise
 finally: con.close()
 print(json.dumps({"imported":len(rows),"source_batch":a.source_batch,"source_sha256":digest,"database":db_path},indent=2))
if __name__=="__main__": main()
