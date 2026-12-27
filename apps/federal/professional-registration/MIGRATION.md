# Controlled nationwide register migration

The migration scripts are offline operator tools. They must only be run with a register export formally supplied and authorised by the relevant council. Never scrape public search results or infer missing registration data.

## CSV schema

Both council exports must contain these columns:

```csv
registration_no,full_name,qualification,institution,category,status,valid_until,graduation_year
```

- PM&DC categories: `MEDICAL`, `DENTAL`.
- PEC categories: `REGISTERED_ENGINEER`, `PROFESSIONAL_ENGINEER`.
- Status: `ACTIVE`, `EXPIRED`, `SUSPENDED`, `CANCELLED`.
- Use the council's authoritative existing registration number and exact reconciled status. Leave `valid_until` blank only when the source register confirms no expiry.
- Do not include CNIC, passport numbers, personal phone numbers, home addresses or medical information.

## Import

Run from the repository root after creating the target service database by starting the relevant app once (so its schema exists). Set DB_PATH explicitly so the offline script writes to the exact database used by the service.

PM&DC:

```bash
DB_PATH=apps/federal/pmdc-registry/app/pmdc.sqlite3 python apps/federal/pmdc-registry/scripts/import_council_register.py /secure/path/pmdc-export.csv --source-batch PMDC-COUNCIL-BATCH-001 --confirm-council-authorized
```

PEC:

```bash
DB_PATH=apps/federal/pec-registry/app/pec.sqlite3 python apps/federal/pec-registry/scripts/import_council_register.py /secure/path/pec-export.csv --source-batch PEC-COUNCIL-BATCH-001 --confirm-council-authorized
```

The script validates required fields, categories, statuses, year ranges, duplicate registration numbers within the file and conflicts with existing database records. It runs the import in one SQLite transaction and records the source batch and SHA-256 of the source CSV in the internal application/audit trail. Any conflict aborts the batch.

## Required sign-off before production

1. Council provides the signed source export and confirms it is the authoritative master.
2. Reconcile duplicates, name changes, foreign/local qualifications, expiry, suspension, cancellation, disciplinary restrictions and any pending corrections with the council.
3. Preserve original registration numbers; never issue replacements during migration.
4. Run a dry-run reconciliation outside production and agree totals and exception reports with the council.
5. Obtain signed migration manifest and formal council approval.
6. Back up and import into a protected staging database; sample-verify records against the source council register.
7. Obtain written cutover approval and establish the council's sole writable register policy before any production use.

The development importer does not establish legal registration, validate a person's identity, or supersede either council's official register.
