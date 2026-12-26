# Federal synthetic identity provider

This independently buildable service is the NADRA-style identity authority demonstrator for the government proof of concept. It owns its synthetic citizen database, centre enrolment workflow, identity issuance demonstration, and X-Road provider contract.

**Fictional data only.** This is an independent software proof of concept, not NADRA, not affiliated with any government entity, and not connected to official records. Do not enter real citizen data or use these workflows for legally valid identity enrolment.

## Centre enrolment workflow

Centre staff are provisioned through the local `NADRA_CENTRE_API_KEYS` environment variable. Its JSON object maps a demo bearer key to staff claims. Example for an isolated workstation:

```json
{
  "replace-with-a-long-random-demo-key": {
    "staff_id": "STAFF-SYN-CENTRE-01",
    "centre_id": "CENTRE-SYN-KHI-01",
    "roles": ["ENROLMENT_OFFICER"]
  },
  "replace-with-another-long-random-demo-key": {
    "staff_id": "STAFF-SYN-SUPERVISOR-01",
    "centre_id": "CENTRE-SYN-KHI-01",
    "roles": ["CENTRE_SUPERVISOR"]
  }
}
```

Never use the example values as credentials. Do not commit real keys. This environment-based mechanism is only a local PoC stand-in for managed staff identity, MFA, and central workforce access management.

Set `NADRA_CENTRE_API_KEYS` in the local `.env` file before starting Compose. The application deliberately disables centre operations with HTTP 503 when no staff keys are configured.

Submit a synthetic enrolment as an enrolment officer:

```http
POST /api/v1/centres/enrolments
Authorization: Bearer <officer-demo-key>
Content-Type: application/json
```

Requests must use a reserved fictional identifier in the `00000-0000000-0` pattern and fictional data. Applications are scoped to the submitting centre and start as `PENDING`.

A different centre supervisor reviews the application:

```http
POST /api/v1/centres/enrolments/{application_id}/decision
Authorization: Bearer <supervisor-demo-key>
Content-Type: application/json

{"decision":"APPROVE","reason":"Synthetic demonstration documents reviewed"}
```

Approval creates a stable synthetic `citizen_id` and an active synthetic citizen record. Rejection does not create an identity. A staff member cannot approve their own submission. Every submission and decision creates an audit event. Centre staff can list and retrieve only their centre's applications; audit history is restricted to supervisors and administrators.

## Citizen self-service account foundation

After supervisor approval, a supervisor may issue a single-use activation code using `POST /api/v1/centres/enrolments/{application_id}/activation-code`. It expires after 30 minutes and only its SHA-256 hash is stored. For this local demo the code is returned once in the API response; a real service must deliver it through a controlled in-person process to the verified person.

The citizen activates with their synthetic citizen ID, activation code, and a password of at least 12 characters at `POST /api/v1/citizen-accounts/activate`. Passwords use salted PBKDF2-HMAC-SHA256; opaque bearer sessions are stored as hashes, expire after 30 minutes, and rotate at login. Use the returned bearer token with `GET /api/v1/citizens/me` and `POST /api/v1/citizen-accounts/logout`. The self-profile response omits CNIC.

This remains a synthetic local demonstration, not proof of real identity or production authentication. MFA, recovery, rate limiting, device management, and production revocation are not implemented. Activation-code delivery is not production safe. Profile changes are submitted as pending requests and only update the authoritative synthetic record after supervisor approval. Synthetic card requests follow a separate approval and issuance step; issuance creates a reference only, not a physical or legally valid card.

## Citizen service requests

Authenticated citizens may submit profile changes at `POST /api/v1/citizens/me/profile-change-requests`. Only name and address/administrative-location fields are accepted; CNIC, date of birth, gender, and identity status cannot be changed through this endpoint. Proposed values remain pending until a supervisor approves them. Rejection leaves the authoritative record unchanged.

Citizens may request a synthetic new, replacement, or renewal card at `POST /api/v1/citizens/me/card-requests`, and track both request types at `GET /api/v1/citizens/me/service-requests`. Supervisors review requests using `GET /api/v1/centres/service-requests` and `POST /api/v1/centres/service-requests/{request_id}/decision`. An approved card request is completed using `POST /api/v1/centres/service-requests/{request_id}/issue-card`, which generates a synthetic reference only. It does not generate a printable card, chip, QR credential, or legally valid identity document. Requests are centre-scoped through the original synthetic enrolment centre; administrators can review across centres.


## Citizen notification inbox

Authenticated citizens receive privacy-minimal in-app notifications when they submit profile/card/family relationship requests, when a related citizen is asked for consent, and when staff approve or reject them. The synthetic card lifecycle also emits notices for production start, production completion, dispatch, and delivery. Notification text contains no CNIC, address, date of birth, or other profile values.

- `GET /api/v1/citizens/me/notifications` — list the signed-in citizen's newest notices; supports `unread_only=true` and a bounded `limit`.
- `POST /api/v1/citizens/me/notifications/{notification_id}/read` — mark one of the caller's notices as read.
- `POST /api/v1/citizens/me/notifications/read-all` — mark all of the caller's notices as read.

The inbox is authenticated and strictly scoped to the current citizen. These are in-app records only; no SMS, email, push provider, or external delivery service is contacted. The notification table is registered with the identity provider's existing SQLAlchemy metadata and is created by its startup schema initialization.


## Family relationship registration and review

An authenticated citizen can submit a synthetic relationship request to another activated or not-yet-activated synthetic citizen using `POST /api/v1/citizens/me/family-relationship-requests`. The other citizen receives an in-app consent notice and must accept through `POST /api/v1/citizens/me/family-relationship-requests/{request_id}/consent` before a supervisor can approve it. Declining closes the request. This two-party consent step prevents one account from unilaterally asserting a relationship.

Supervisors can review requests using `GET /api/v1/centres/family-relationship-requests` and decide using `POST /api/v1/centres/family-relationship-requests/{request_id}/decision`. Non-admin supervisors can see or decide a request only when both synthetic citizens have approved enrolments at that same centre. Administrators can review across centres. Every submission, consent response, and staff decision is recorded in a separate audit history.

Citizens can view their own approved relationship links at `GET /api/v1/citizens/me/family-relationships` and their submitted requests at `GET /api/v1/citizens/me/family-relationship-requests`. This feature creates a reviewed relationship graph only; it does not merge `family_id` values, alter a citizen's identity profile, or establish a legally recognized kinship status. All records are fictional demonstration data.


## Browser portal

The identity-provider image includes a same-origin browser portal at `/` (assets under `/portal/`). It provides:

- Citizen sign-in and one-time account activation.
- A synthetic profile overview and family relationship request/consent flow.
- Approved family-link display, service request submission/tracking, and notification inbox.
- Centre supervisor/admin sign-in using a provisioned demo bearer key, a centre-scoped family review queue, service-request review and synthetic card-reference issuance, approval/rejection controls, and audit history.

The portal calls the existing API routes directly; it does not introduce a second identity store or bypass API authorization. Citizen bearer tokens and staff API keys are held in page memory only and are not written to browser storage. Refreshing the page signs the user out. The UI is intentionally a local demonstration, not production authentication: there is no MFA, secure credential recovery, CSRF protection for cookie sessions, rate limiting, or production identity federation. Keep the service on a trusted development network and do not enter real personal data.

Open `http://localhost:8000/` after starting the identity-provider service. Configure `NADRA_CENTRE_API_KEYS` with a `CENTRE_SUPERVISOR` or `NADRA_ADMIN` role to use the staff workspace. Citizen accounts must first be approved and activated through the existing centre activation workflow.

## API

- `POST /api/v1/centres/enrolments` — submit centre enrolment.
- `GET /api/v1/centres/enrolments` — list this centre's applications; optional `status` filter.
- `GET /api/v1/centres/enrolments/{application_id}` — retrieve a centre-scoped application.
- `POST /api/v1/centres/enrolments/{application_id}/decision` — supervisor/admin approval or rejection.
- `GET /api/v1/centres/enrolments/{application_id}/audit` — supervisor/admin audit history.
- `POST /api/v1/centres/enrolments/{application_id}/activation-code` — issue one-time activation code.
- `POST /api/v1/citizen-accounts/activate` and `POST /api/v1/citizen-accounts/login` — activate/login.
- `GET /api/v1/citizens/me` and `POST /api/v1/citizen-accounts/logout` — authenticated self-service profile/logout.
- `POST /api/v1/citizens/me/profile-change-requests` — submit a reviewed profile change.
- `POST /api/v1/citizens/me/card-requests` and `GET /api/v1/citizens/me/service-requests` — request and track synthetic card services.
- `POST /api/v1/citizens/me/family-relationship-requests`, `POST /api/v1/citizens/me/family-relationship-requests/{request_id}/consent`, and `GET /api/v1/citizens/me/family-relationships` — request, consent to, and view reviewed synthetic family links.
- `GET /api/v1/centres/family-relationship-requests`, `POST /api/v1/centres/family-relationship-requests/{request_id}/decision`, and `GET /api/v1/centres/family-relationship-requests/{request_id}/audit` — supervisor queue, decision, and audit history.
- `GET /api/v1/centres/service-requests`, `POST /api/v1/centres/service-requests/{request_id}/decision`, and `POST /api/v1/centres/service-requests/{request_id}/issue-card` — supervisor queue, review, and synthetic card issuance.
- `POST /api/v1/identity/verify` — existing synthetic identity verification contract published through X-Road.

## Run locally

```bash
python -m venv .venv
. .venv/bin/activate
pip install -r requirements.txt
export NADRA_CENTRE_API_KEYS='{"demo-key":{"staff_id":"OFFICER-1","centre_id":"CENTRE-1","roles":["ENROLMENT_OFFICER"]},"demo-supervisor-key":{"staff_id":"SUPERVISOR-1","centre_id":"CENTRE-1","roles":["CENTRE_SUPERVISOR"]},"demo-admin-key":{"staff_id":"ADMIN-1","centre_id":"CENTRE-1","roles":["NADRA_ADMIN"]}}'
uvicorn app.main:app --reload --port 8000
```

The service creates its synthetic schema and seeds fictional records at startup. Configure `FEDERAL_IDENTITY_DATABASE_URL` to use a dedicated database; the default is a local SQLite file.

## Test

Run the API and portal browser suites (Chromium):

```bash
pip install -r requirements-e2e.txt
python -m playwright install chromium
python -m pytest -q
```

The browser suite starts an isolated SQLite-backed demo server and verifies the citizen activation, relationship submission, second-party consent, supervisor audit/approval, and approved-link display journey. CI installs Chromium with its system dependencies and runs the same suite. Environments without Playwright skip only the browser test; the API suite remains runnable with `requirements.txt`.

The environment-key mechanism is not production authentication. Before any real deployment, replace it with managed workforce IAM, MFA, short-lived signed sessions, formal centre/staff provisioning and revocation, separation-of-duties controls, protected audit storage, privacy/legal review, and independent security testing. The next citizen self-service stage must add identity-holder authentication and proof-of-possession; a CNIC or synthetic identity reference alone must never grant access.


## Visual family tree

Authenticated citizens can view a bounded, multi-generation graph of their approved synthetic family links:

- `GET /api/v1/citizens/me/family-tree?depth=3` — returns the signed-in citizen's connected graph, generation-distance groups, and approved relationship edges. Depth is bounded from 1 to 5 and traversal is capped at 100 people.
- The citizen portal includes a Family tree section alongside Family links. It displays connected people by graph distance and lists the approved relationship edges.
- The endpoint returns only synthetic records and explicitly identifies its source as `APPROVED_SYNTHETIC_RELATIONSHIPS`; it does not query or claim access to NADRA records.

The graph is a consent-approved relationship network, not a legal genealogy engine. It is limited to synthetic records and must not be inferred to represent authoritative NADRA data.


## Family corrections and historical annotations

- `GET /api/v1/citizens/me/family-corrections` lists correction requests visible to the signed-in citizen; `POST /api/v1/citizens/me/family-relationships/{relationship_id}/corrections` submits a proposed correction.
- `POST /api/v1/citizens/me/family-corrections/{correction_id}/consent` records the other citizen's acceptance or decline.
- `GET /api/v1/centres/family-corrections`, `POST /api/v1/centres/family-corrections/{correction_id}/decision`, and `GET /api/v1/centres/family-corrections/{correction_id}/audit` provide the scoped review queue, decision, and audit history.
- Citizens involved in an approved synthetic family link can submit a proposed relationship-type correction.
- The other citizen must explicitly accept the proposed correction before centre staff can approve it.
- Centre supervisors and NADRA demo administrators can review pending corrections within the existing centre-scoping rules; approved corrections update the synthetic relationship edge and retain a dedicated audit history.
- The staff portal includes a Family corrections queue with decision and audit actions.
- `GET/POST /api/v1/citizens/{citizen_id}/family-history-events` lets NADRA demo administrators list and record synthetic deceased-member annotations, historical notes, and status clarifications against synthetic citizen records. These are separate historical annotations; they do not mutate the citizen's identity status or assert legal proof of death.
- The family tree includes those annotations on the relevant synthetic person cards.
- New SQLAlchemy tables are created through the application's existing metadata initialization. Deployments using externally managed schemas should apply the equivalent schema migration before deploying the application code.

All these capabilities are demonstration workflows only. They do not amend, verify, or retrieve official NADRA records.


## Synthetic fraud-risk and family-network screening

The staff portal now includes a **Fraud screening** workspace for NADRA demo administrators. It runs explainable rule-based checks against synthetic citizen, enrolment, approved family-link, and historical-annotation data.

- `POST /api/v1/centres/fraud-scans` runs a scan and records its execution summary.
- `GET /api/v1/centres/fraud-findings?status=OPEN&limit=100` lists findings; supported statuses are `OPEN`, `INVESTIGATING`, `CONFIRMED_ANOMALY`, `CLEARED`, `STALE`, and `ALL`. An optional severity filter supports `LOW`, `MEDIUM`, `HIGH`, and `CRITICAL`.
- `GET /api/v1/centres/fraud-scans` lists recent scan runs.
- `GET /api/v1/centres/fraud-risk-summary?limit=25` returns person-level triage summaries, grouped by citizen and sorted by an explainable index. The index starts with the strongest active finding and adds a small increment for each additional distinct rule; it is not a probability or a determination.
- `POST /api/v1/centres/fraud-findings/{finding_id}/review` records an officer decision and reason.
- `GET /api/v1/centres/fraud-findings/{finding_id}/audit` returns the finding's detection and review audit trail.

Current rules flag cross-table duplicate identity identifiers, exact duplicate profile attributes, repeated enrolment profiles, coordinated enrolment submission bursts, invalid or future dates of birth, implausible parent/child age gaps, duplicate family edges, directed parent/child lineage cycles, connected relationship networks spanning multiple declared family references, unusually large or geographically dispersed family-reference clusters, shared-address clusters across multiple family references, records without approved family links, and active-status conflicts with synthetic deceased annotations. Enrolment correlation is restricted to applications using the reserved fictional identifier pattern (`00000-0000000-0`); application findings are attached only to an already linked synthetic citizen, and evidence contains application references and aggregate counts rather than raw identity/profile values. A coordinated burst means at least five applications with at least four distinct normalized profiles from one submitting account at one centre within a rolling 30-minute window. Batch processing can be legitimate, so this is a review lead only. Findings include a severity, a triage score, a concise explanation, and structured evidence. Re-running a scan refreshes matching findings rather than creating a new copy each time. Findings not reproduced by a later completed scan are retained with status `STALE` and a `NO_LONGER_OBSERVED` audit event; if a stale signal reappears, it returns to `OPEN` with a `REOBSERVED` audit event. Cleared findings remain cleared, and stale findings are excluded from person-level active triage summaries.

**Important safeguards:** these are indicators for human investigation, not findings of fraud, proof that a person is fictitious, or legal determinations. A record without family links may be entirely legitimate. The scanner never suspends a record, changes identity status, denies a service, or edits source identity data. Scan and review endpoints are restricted to the `NADRA_ADMIN` demo role. The implementation is limited to synthetic demonstration data and is not connected to NADRA or any live government registry.

The new scan, finding, and audit tables are created by the application's existing SQLAlchemy metadata initialization. Deployments with externally managed schemas must apply equivalent migrations before rollout.


### Fraud investigation case management

NADRA demo administrators can group one or more screening findings into a separately tracked investigation case. The staff portal supports case creation from selected findings, assignment to a staff identifier, status updates, evidence notes, attached-finding review, and a complete case audit history.

- POST /api/v1/centres/fraud-cases — create a case from 1–50 existing synthetic findings (title, optional summary, priority, and finding_ids).
- GET /api/v1/centres/fraud-cases?status=ALL&limit=100 — list cases; status filters are OPEN, IN_REVIEW, RESOLVED, CLOSED, and ALL.
- GET /api/v1/centres/fraud-cases/{case_id} — retrieve case details, attached findings, evidence notes, and audit history.
- POST /api/v1/centres/fraud-cases/{case_id}/assignment — assign a staff identifier or clear the assignment with assigned_to set to null.
- POST /api/v1/centres/fraud-cases/{case_id}/status — change case status with a reason; supported statuses are OPEN, IN_REVIEW, RESOLVED, and CLOSED.
- POST /api/v1/centres/fraud-cases/{case_id}/findings — attach an additional finding.
- POST /api/v1/centres/fraud-cases/{case_id}/evidence — append an officer evidence note, optionally linked to a finding already attached to the case. Notes are append-only in the case record.

Every case creation, finding attachment, assignment, status change, and evidence entry creates a case audit event. Evidence is a text note and optional source reference, not a file-upload or evidence-verification system. Do not enter real personal data, credentials, or unredacted identity documents. Case assignment records the supplied staff identifier; it is not a workforce directory lookup or a substitute for managed IAM. All case endpoints enforce the NADRA_ADMIN demo role and validate that attached findings are anchored to synthetic citizens. Case status and evidence do not automatically change a finding's review status, citizen identity status, enrolment outcome, or service eligibility.

The case, finding-link, evidence, and audit tables are registered with the existing SQLAlchemy metadata initialization. Deployments with externally managed schemas must apply equivalent migrations before rollout.
