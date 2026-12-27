# Education domain — standalone X-Road future implementation

An independently developed, synthetic-data education domain for the future Pakistan X-Road ecosystem. This application owns its data model, APIs, role model, workflows, storage, portals, and service contract. It is not an extension of an existing national education framework and has no live integrations with HEC, IBCC, BISE, FBISE, Wifaq, schools, universities, NADRA, or government systems. Published authority rules are treated as policy inputs only; this demonstrator does not impersonate an authority or issue legally valid decisions.

## Non-integration and standalone boundary

- No existing education-management framework, national student database, government portal, identity platform, or third-party education API is a dependency.
- No live HEC, IBCC, BISE, FBISE, Wifaq, university, school, or madrasa endpoint is called. No external account, API key, database connection, webhook, or data feed is configured.
- HEC/IBCC requirements and institution lists are modeled as locally maintained policy data with source references. They do not establish a technical relationship, partnership, approval, or data exchange with those authorities.
- The application is a future X-Road member service. The service contract is published for later registration by an authorised operator; local Docker network placement alone does not create X-Road connectivity or trust.
- Inter-domain exchange must use versioned, purpose-limited X-Road service contracts. No direct cross-domain database access or internal-module imports are permitted.
- All current records, identifiers, decisions, and evidence declarations are synthetic. A future production rollout requires legal authority, approved governance, security accreditation, privacy assessment, and formal institutional onboarding.


## Authority boundaries

- Schools and universities create their own student enrollment records and append academic events. Each learner has one globally unique national `student_ref` (synthetic `SYN-STU-` in this demonstrator); school, board and university enrolments all reference that same key so the education history can continue from Grade 1 through university.
- Provincial BISE and federal FBISE board operators issue Matric and Intermediate examination credentials from their own examination registers. FBISE is a distinct federal statutory board; schools must have an active registry affiliation with FBISE before FBISE can create examination enrolments for their students.
- BBTE-authorized board operators issue only the supported synthetic DAE and D.Com technical diplomas from BBTE-owned examination enrollments; BBTE remains distinct from BBISE.
- Wifaq ul Madaris is modeled as a separate federal-level Deeni examination authority. Recognized madrasas register their own students and study enrolments; Wifaq can create examination enrolments only for students linked to an actively affiliated madrasa and issue only matching Deeni qualification credentials.
- A school or madrasa owns its student record. Board examination enrolments are separate records, linked through a National Registry-approved school-to-FBISE or madrasa-to-Wifaq affiliation; board users do not gain access to the institution's full student register.
- University registrars issue transcripts, degrees, and diplomas for their own enrollments.
- Each BISE/FBISE verifies its own issued SSC/HSSC source credentials; Wifaq verifies its own Deeni Asnad. IBCC does not replace an issuer's source verification.
- A university verifies its own transcripts/degrees against its academic records; HEC does not replace the issuing university's verification.
- IBCC separately decides eligible SSC/HSSC and recognized Deeni sanad attestation/equivalence cases; HEC separately decides eligible higher-education degree-attestation cases and its distinct Deeni Asnad equivalence remit.
- The original institution remains the source of truth. A submitted credential is **PENDING** until the relevant authority makes a recorded decision.
- The API deliberately accepts only reserved `SYN-STU-` and `SYN-SUBJECT-` identifiers. It does not accept or store CNICs.

## Run locally

```bash
cd apps/federal/education-registry
python -m venv .venv && . .venv/bin/activate
pip install -r requirements.txt
export EDUCATION_API_KEYS='{"demo-admin":{"actor_id":"demo-admin","role":"NATIONAL_ADMIN"}}'
uvicorn app.main:app --reload
```

The API starts with an isolated SQLite database by default. Configure `EDUCATION_DATABASE_URL` for another database. API keys are configured as JSON mapping opaque bearer tokens to `actor_id`, `role`, and (for institution-bound users) `institution_id`. Never use sample keys or SQLite defaults with real data.

### Docker Compose

The root `compose.yaml` keeps the education API on a private, internal backend network. It has no published host port and is not directly attached to the X-Road network. The default local Compose stack therefore does not expose the credential-verification operation to X-Road.

The optional `xroad-education-ingress` profile adds:
- dedicated education provider Security Server `ss4`;
- Nginx ingress reachable from the X-Road network and private application backend;
- mutual TLS validation of the connecting Security Server client certificate;
- a private proxy-to-application token that the application checks before trusting forwarded X-Road identity metadata.

Before starting that profile, set `EDUCATION_API_KEYS` and a unique high-entropy `EDUCATION_XROAD_INGRESS_TOKEN` in the root `.env`. Provision the ingress certificate, private key, and dedicated Security Server client CA under the ignored local directory `secrets/education-xroad-ingress/`. See [the ingress deployment guide](../../../deploy/xroad-education-ingress/README.md) for the exact files and operator setup.

Start the profile only after provisioning the trust material:

```bash
docker compose --profile xroad-education-ingress up --build education-registry-api education-xroad-ingress ss4
```

The profile publishes only SS4 management/client ports on loopback. The education API itself is not published. SS4 member registration, trust-anchor installation, its client certificate, service ACL, and service-description configuration remain explicit operator tasks. The ingress validates a Security Server TLS client certificate; the application then checks the forwarded X-Road client/service identifiers against its own local policy. This is not citizen identity proof or legal authorization.

For domain-workflow development without X-Road, run the Python application directly using the local development command above. The credential-verification endpoint intentionally returns 503 unless the trusted ingress token and identity context are present. CI compiles the app and runs API and provider-authorization tests.

## Roles

`NATIONAL_ADMIN`, `BALOCHISTAN_DIRECTORATE`, `BALOCHISTAN_DEO`, `SCHOOL_REGISTRAR`, `MADRASA_REGISTRAR`, `BOARD_OFFICER`, `MADRASA_BOARD_OFFICER`, `IBCC_OFFICER`, `UNIVERSITY_REGISTRAR`, `HEC_OFFICER`, `STUDENT` (OIDC claims must include `education_role=STUDENT` and a reserved synthetic `student_ref`).

## Initial endpoints

| Method | Endpoint | Access |
|---|---|---|
| POST | `/api/v1/education/institutions` | NATIONAL_ADMIN |
| POST | `/api/v1/education/institution-scopes` | NATIONAL_ADMIN (Balochistan school/DEO administrative metadata) |
| POST | `/api/v1/education/institution-affiliations` | NATIONAL_ADMIN (recognized SCHOOL→FBISE or MADRASA→WIFAQ_UL_MADARIS) |
| POST | `/api/v1/education/institution-student-links` | NATIONAL_ADMIN (link an existing synthetic student to a school/madrasa after source/transfer checks) |
| GET | `/api/v1/education/institution-affiliations` | SCHOOL_REGISTRAR or MADRASA_REGISTRAR (own institution only) |
| GET | `/api/v1/education/deo/balochistan/schools` | BALOCHISTAN_DEO (assigned district only) |
| POST | `/api/v1/education/institutions/{id}/status` | HEC_OFFICER (university suspend/reinstate) |
| POST/GET | `/api/v1/education/campuses` | UNIVERSITY_REGISTRAR (submit/list own); HEC_OFFICER (list all) |
| POST | `/api/v1/education/campuses/{id}/decision` | HEC_OFFICER (initial approval/rejection) |
| POST | `/api/v1/education/campuses/{id}/status` | HEC_OFFICER (suspend/reinstate) |
| POST | `/api/v1/education/program-recognitions` | UNIVERSITY_REGISTRAR (submit) |
| GET | `/api/v1/education/program-recognitions` | Owning university; HEC (all) |
| POST | `/api/v1/education/program-recognitions/{id}/decision` | HEC_OFFICER (initial approval/rejection) |
| POST | `/api/v1/education/program-recognitions/{id}/status` | HEC_OFFICER (suspend/reinstate) |
| POST | `/api/v1/education/students` | SCHOOL_REGISTRAR, MADRASA_REGISTRAR, UNIVERSITY_REGISTRAR |
| POST | `/api/v1/education/enrollments` | SCHOOL_REGISTRAR, MADRASA_REGISTRAR, BOARD_OFFICER, MADRASA_BOARD_OFFICER, UNIVERSITY_REGISTRAR |
| POST | `/api/v1/education/enrollments/{id}/events` | Owning school/university |
| POST/GET | `/api/v1/education/enrollments/{id}/semesters` | Owning university; HEC; owning student (GET) |
| POST | `/api/v1/education/enrollments/{id}/graduation-assessment` | Owning university |
| POST | `/api/v1/education/credentials` | BOARD_OFFICER (BISE/FBISE/BBTE), MADRASA_BOARD_OFFICER (Wifaq), UNIVERSITY_REGISTRAR |
| POST | `/api/v1/education/credentials/{id}/verify` | Issuing board officer (including Wifaq) or UNIVERSITY_REGISTRAR only; issuer must match the credential |
| POST | `/api/v1/education/credentials/{id}/revoke` | Issuing board officer (including Wifaq) or UNIVERSITY_REGISTRAR |
| POST | `/api/v1/education/ibcc/attestations` | STUDENT (own issuer-verified BISE/FBISE SSC/HSSC, BBTE technical or Wifaq Aama/Khasa credential) |
| GET | `/api/v1/education/ibcc/attestations` | STUDENT (own); IBCC_OFFICER (all) |
| GET | `/api/v1/education/ibcc/technical-credentials` | IBCC_OFFICER (BBTE DAE/D.Com only) |
| GET | `/api/v1/education/ibcc/madaris-credentials` | IBCC_OFFICER (Wifaq Sanvia Aama/Khasa only) |
| GET | `/api/v1/education/ibcc/credentials` | IBCC_OFFICER (BISE/FBISE SSC/HSSC only) |
| GET | `/api/v1/education/madrasa/students` | Owning MADRASA_REGISTRAR |
| GET | `/api/v1/education/madrasa/enrollments` | Owning MADRASA_REGISTRAR |
| POST | `/api/v1/education/ibcc/attestations/{id}/decision` | IBCC_OFFICER |
| POST | `/api/v1/education/hec/attestations` | STUDENT (own issuer-verified university credential) |
| GET | `/api/v1/education/hec/attestations` | STUDENT (own); HEC_OFFICER (all) |
| POST/GET | `/api/v1/education/hec/deeni-equivalence` | STUDENT (own applications); HEC_OFFICER (review queue) |
| POST | `/api/v1/education/hec/deeni-equivalence/{application_id}/decision` | HEC_OFFICER (reasoned approve/reject) |
| POST | `/api/v1/education/hec/attestations/{id}/decision` | HEC_OFFICER |
| GET | `/api/v1/education/students/{ref}/history` | NATIONAL_ADMIN (all); institution registrars (their own institution only) |
| GET | `/api/v1/education/credentials/{id}/public-verification` | Allow-listed X-Road consumer only; trusted ingress required |
| GET | `/api/v1/education/audit` | NATIONAL_ADMIN |

## X-Road provider access boundary

The public-verification path is no longer an anonymous public endpoint. It requires a trusted `XRoadCallerContext` injected into the request by a future authenticated Security Server ingress adapter. The implementation deliberately ignores caller-supplied `X-Road-Client` headers. Until that adapter and its network isolation are deployed, the endpoint returns `503 Trusted X-Road ingress is not configured` (fail closed). A valid trusted context is then checked against `xroad/policies/education-provider-access.json` for the exact client, service, operation, purpose, and one-record scope. Allow and deny decisions are written to the education audit log with client/service, purpose, correlation ID, resource reference, decision, timestamp, and reason.

This is application-side authorization scaffolding, not proof that an X-Road Security Server or cryptographic identity validation is deployed. Do not mark the service operational or connect real data until the ingress adapter is security-reviewed, bound to the provider network path, and tested end-to-end with a registered Security Server. All current allowed examples remain synthetic-only.

## HEC program and campus recognition workflow

A university registrar submits a synthetic recognition record for an HEC-approved campus and program code/title, level, and validity period. An HEC officer records one APPROVED or REJECTED initial decision with a reason. HEC can subsequently suspend an approved campus or program recognition, then reinstate a suspended record with a reason. New university enrollments require an approved campus and an approved program recognition for that same campus, title, and level covering the enrollment start date. Suspended campuses and programs cannot authorize new enrollments. Existing records are retained. Recognition listing reports an approved record as EXPIRED when its valid_until date has passed; expiry does not erase or rewrite its original decision. After expiry, a university may submit a new recognition record as a renewal, subject to a fresh HEC decision. Only one pending or currently effective approved recognition for a campus/program code may exist at a time. Every suspension and reinstatement is appended to the audit log.

| Method | Endpoint | Access |
|---|---|---|
| POST | /api/v1/education/program-recognitions | Owning UNIVERSITY_REGISTRAR |
| GET | /api/v1/education/program-recognitions | Owning UNIVERSITY_REGISTRAR; HEC_OFFICER (all) |
| POST | /api/v1/education/program-recognitions/{id}/decision | HEC_OFFICER |

### HEC suspension and renewal controls

| Method | Endpoint | Access |
|---|---|---|
| POST | `/api/v1/education/campuses/{id}/status` | HEC_OFFICER (`SUSPEND` / `REINSTATE`) |
| POST | `/api/v1/education/program-recognitions/{id}/status` | HEC_OFFICER (`SUSPEND` / `REINSTATE`) |

Status changes require a reason and are recorded as separate audit events. Repeated or invalid transitions are rejected. Expired approvals remain visible in history, and renewal creates a new pending record rather than overwriting the prior approval.

## University semester and graduation workflow

University registrars can record one result per academic period with attempted/earned credits, GPA (0–4), and academic standing. A graduation assessment computes earned credits and credit-weighted cumulative GPA against institution-supplied thresholds (defaults: 120 credits and 2.0 CGPA). A degree credential cannot be issued until a current assessment is ELIGIBLE. Recording a later semester result supersedes previous graduation assessments; the university must reassess before degree issuance. These thresholds are configurable demo rules, not a claim about every HEC program or university policy.

| Method | Endpoint | Access |
|---|---|---|
| POST | /api/v1/education/enrollments/{id}/semesters | Owning UNIVERSITY_REGISTRAR |
| GET | /api/v1/education/enrollments/{id}/semesters | Owning UNIVERSITY_REGISTRAR; HEC_OFFICER; owning STUDENT |
| POST | /api/v1/education/enrollments/{id}/graduation-assessment | Owning UNIVERSITY_REGISTRAR |

## Federal examination boards and Deeni Madaris

The board portal is served at `/board/` for BISE, FBISE, BBTE and Wifaq institution-bound accounts. `BOARD_OFFICER` is used for BISE/FBISE/BBTE; Wifaq uses the separate `MADRASA_BOARD_OFFICER` role. Issuer verification and revocation remain bound to the exact issuing institution.

- **FBISE:** institution type `FBISE`; issues only `MATRIC_CERTIFICATE` and `INTERMEDIATE_CERTIFICATE` for its own SSC/HSSC examination enrolments. Before creating those enrolments, the school must be registered as `SCHOOL`, the board as `FBISE`, both recognized, and the National Registry administrator must create an active school-to-FBISE affiliation. A student is eligible for that board enrolment only if the student's synthetic student record was registered by the affiliated school. This models the board's affiliated-school examination relationship; it does not claim FBISE jurisdiction over every school in Pakistan.
- **Wifaq ul Madaris:** institution type `WIFAQ_UL_MADARIS`; registrar role `MADRASA_REGISTRAR`; board role `MADRASA_BOARD_OFFICER`. Madrasas are registered as `MADRASA`. National Registry administration must create an active madrasa-to-Wifaq affiliation before Wifaq can create the student's board examination enrolment. Supported qualification levels are `SANVIA_AAMA`, `SANVIA_KHASA`, `SHAHADAT_UL_ALIA`, and `SHAHADAT_UL_ALAMIA`; the board can issue only the matching credential type. `MUTAWASSITA` is represented as a study level, not an issuable sanad in this pilot.
- **School and madrasa workspaces:** `/school/` displays each school's active FBISE affiliation; `/madrasa/` lets a madrasa registrar maintain its own synthetic student register, study enrolments and view its active Wifaq affiliation. `/board/` provides the shared issuer workflow for the relevant board roles.
- **IBCC:** issuer-verified FBISE SSC/HSSC and Wifaq Sanvia Aama/Khasa credentials can be submitted for separate IBCC attestation. IBCC's Wifaq queue is `GET /api/v1/education/ibcc/madaris-credentials`. Wifaq Aama/Khasa equivalence applications require the corresponding additional-subject evidence: Urdu, English and Pakistan Studies for Aama; Urdu, English and two elective-subject passes for Khasa. The API records the evidence labels supplied by the synthetic student in a separate evidence table; it does not validate external examination results or documents. The real IBCC documentary process, including original sanads, Kashf-ul-Darajat and sealed issuer verification, is not implemented.
- **Higher Deeni qualifications:** HEC Deeni Asnad equivalence is now modeled as a separate, HEC-officer-decided workflow at `POST/GET /api/v1/education/hec/deeni-equivalence` and `POST /api/v1/education/hec/deeni-equivalence/{application_id}/decision`. Shahadatul Alia is mapped to Bachelor (Pass), 14 years, only after approved-institution and Wafaq issuer verification, IBCC-approved Sanvia Aama and Khasa equivalence applications, Bachelor-level English and Pakistan Studies passes, and E-02/Nazim, identity, sanad-copy, Kashful Darajat, year-wise study and originals-by-courier evidence. Shahadatul Almiya is mapped to MA Arabic/Islamic Studies, 16 years, only after the relevant IBCC Aama/Khasa verification, all required sanad/Kashful Darajat and Gazette/E-02 evidence, identity matching, and the HEC-approved mode-of-study checks. Dars-e-Nizami applications record per-sanad study periods (minimum two years each); Almiya additionally enforces the HEC-published two-year gap between successive sanad examinations. The alternate formal Matric/Intermediate/Bachelor mode is restricted to the HEC Annex-C institutions and requires each formal qualification evidence flag. The workflow records an application for HEC review; it does not issue an official HEC equivalence letter, verify physical originals, verify challan payment, or connect to HEC systems. HEC's current published fee is Rs. 2,000 per sanad and its procedure requires original documents plus photocopies by courier to the HEC Local Equivalence Section, Islamabad.

All board affiliations and student references in this demonstrator are synthetic. National administrator provisioning is a development control, not a replacement for official affiliation notifications, recognition records, or live board APIs.

### Official scope references

- [FBISE — Introduction and statutory role](https://www.fbise.edu.pk/introduction.php): federal autonomous board, affiliated institutions and SSC/HSSC examinations. FBISE affiliation is modeled explicitly rather than assumed for every school.
- [IBCC — Requirements for attestation](https://ibcc.edu.pk/attestation/requirements-for-attestation/): includes SSC/HSSC credentials issued by BISEs/BTEs and Shahadat ul Sanwia Aama/Khasa issued by recognized Wafaqs/Tanzeem/Madaris; includes issuer verification requirements for Deeni sanads.
- [IBCC — Equivalence FAQs](https://ibcc.edu.pk/faqs/equivalence-faqs/): lists recognized Deeni qualification-awarding bodies and describes Aama-to-SSC and Khasa-to-HSSC conditional-subject requirements.
- [HEC — Deeni Asnad equivalence procedure](https://www.hec.gov.pk/english/services/students/DES/Pages/Procedure/Deeni-Asnad.aspx): E-02, verified sanad/Kashful Darajat, year-wise study duration, IBCC prerequisite and courier-submission requirements.
- [HEC — Deeni Asnad equivalence FAQs](https://www.hec.gov.pk/english/services/students/DES/Pages/FAQs/FAQs-Deeni.aspx): approved institutions, Alia/Almiya equivalence, Bachelor-level conditional subjects, minimum two-year duration per sanad, Rs. 2,000 fee and documentary checks.
- [HEC — approved Deeni institutions and mode of study (2023 notification)](https://www.hec.gov.pk/english/services/students/DES/Documents/Mode-Education.pdf): Annex B's approved institution list and Annex C's mode-of-study and Almiya examination-gap requirements.

The portal records declared subject evidence for the synthetic IBCC equivalence case; it does not replace IBCC document checks, original sanad inspection, sealed verification from the Wafaq, or final authority review.

## IBCC equivalence workflow

A first-party OIDC student identity is bound to a reserved synthetic `student_ref`. The demonstrator permits an equivalence case to be recorded against issuer-verified BISE/FBISE credentials and eligible Wifaq Sanvia Aama/Khasa credentials, but this must not be interpreted to mean every domestic Matric/Intermediate award requires IBCC equivalence. Actual eligibility is determined under IBCC rules and includes foreign and other eligible qualification pathways; external qualification intake and documentary scrutiny are not fully modeled here. IBCC officers record equivalence decisions independently. IBCC attestation is a separate application and decision workflow; neither IBCC attestation nor equivalence is used as a substitute for the issuing board's source verification. BBTE-issued DAE and D.Com diplomas have their own issuer verification path and may be submitted for a separate IBCC attestation case after BBTE verification. The pilot does not infer equivalence for BBTE diplomas; eligibility must be assessed against current IBCC rules. Duplicate pending applications and repeat decisions are rejected.

| Method | Endpoint | Access |
|---|---|---|
| POST | /api/v1/education/ibcc/applications | STUDENT (own verified board credential) |
| GET | /api/v1/education/ibcc/applications | STUDENT (own); IBCC_OFFICER (all) |
| POST | /api/v1/education/ibcc/applications/{id}/decision | IBCC_OFFICER |

## Student self-service portal

The responsive student workspace is served at `http://localhost:8081/student/`. The student portal uses the first-party OIDC Authorization Code flow with PKCE. The browser keeps the access token and refresh token in memory, uses tab-scoped `sessionStorage` only for the short-lived PKCE verifier/state/nonce, and never asks the learner to paste an API key or student reference. `GET /api/v1/education/student/me` derives the student reference exclusively from the verified OIDC `student_ref` claim; the API returns only that student's enrolments, progress events, semester results, latest graduation assessment, issued credential statuses and IBCC applications. The portal provides an OIDC sign-in and sign-out experience, refreshes short-lived access tokens while the tab remains open, and uses same-origin Nginx proxy routes for `/oidc/` and `/api/`. Students can submit the synthetic IBCC equivalence demonstration for their own issuer-verified BISE/FBISE Matric or Intermediate credential, or Wifaq Sanvia Aama/Khasa sanad when the required additional-subject evidence is supplied; this is not a claim that every local BISE award requires equivalence. The API independently enforces ownership, issuer/type, verification status and duplicate-pending checks.


## First-party student sign-in and portal deployment

The OIDC overlay deploys the student portal as a same-origin browser application at `http://localhost:8081/student/` (loopback only). Nginx serves the static portal and proxies `/api/` to the Education Registry and `/oidc/` to the first-party OIDC provider. The student portal uses the existing public OIDC client `sehat-portal`; the default redirect allow-list includes `http://localhost:8081/student/` and `http://127.0.0.1:8081/student/`. If `OIDC_REDIRECT_URIS` is overridden, retain the exact student portal redirect URI for the host users will open. For a non-local deployment, configure HTTPS and add that exact HTTPS redirect URI to the provider allow-list.

Start the OIDC-enabled stack with:

```bash
docker compose -f compose.yaml -f compose.oidc.yaml up --build -d education-registry-api oidc-provider education-student-portal
```

The Education Registry validates the OIDC issuer, audience, RS256 signature, expiry, and active session. Configure an introspection client for the Education Registry and set `EDUCATION_REGISTRY_API_INTROSPECTION_CLIENT_ID` and `EDUCATION_REGISTRY_API_INTROSPECTION_CLIENT_SECRET` in the deployment environment; the confidential client must also exist in the OIDC provider. Do not disable introspection to make an otherwise unconfigured deployment appear to work.

Student accounts are provisioned in the first-party identity store with the `STUDENT` role and claims `education_role=STUDENT`, `student_ref=SYN-STU-...`, and an optional opaque `actor_id`. For example, after the institution has created the synthetic student record, an authorized offline identity administrator can provision the corresponding account using the OIDC admin CLI:

```bash
docker compose -f compose.yaml -f compose.oidc.yaml exec oidc-provider \
  python -m app.admin create-user \
  --username student-demo-001 \
  --display-name "Synthetic Student" \
  --roles STUDENT \
  --claims '{"education_role":"STUDENT","student_ref":"SYN-STU-0001","actor_id":"student-demo-001"}'
```

The `student_ref` claim must match an existing Education Registry student record. The API rejects missing or non-reserved student references and cannot be directed to another learner's record by changing a URL or request parameter. This command is for synthetic account provisioning; a production account-recovery and identity-proofing journey still requires its own approved workflow.

## Data model

Institution → Student → Enrollment → append-only academic events → issued credential → authority verification decision. The student identity subject reference is an opaque synthetic link, not a CNIC. The national education history is assembled from custodian-owned records; it is not a central authority to silently edit school or university source records.

## Institution recognition and credential revocation

HEC officers can suspend or reinstate a university institution's recognition. A suspended university cannot use institution-bound registry operations until reinstated. The transition requires a reason, is audited, and is limited to university institutions; this demonstrator does not model legal enforcement powers over schools or boards.

The issuing board or university may revoke its own credential with a mandatory reason. Revocation changes its verification status to `REVOKED`, preserves the credential record and source data, and records an audit event. Public verification displays the revoked status; subsequent verification decisions and new IBCC equivalence applications are blocked. Existing pending or approved IBCC applications linked to that credential are changed to `CREDENTIAL_REVOKED` and separately audited. A revoked credential is not silently restored. If an award was issued incorrectly, the issuer must retain the original record and follow a separately governed re-issue/correction process; this demonstrator currently implements revocation, not a full credential replacement chain.

| Method | Endpoint | Access |
|---|---|---|
| POST | `/api/v1/education/institutions/{id}/status` | HEC_OFFICER (`SUSPEND` / `REINSTATE`, universities only) |
| POST | `/api/v1/education/credentials/{id}/revoke` | Issuing BOARD_OFFICER or UNIVERSITY_REGISTRAR |

## HEC administration frontend

The responsive HEC officer portal is served by the education-registry API at `http://localhost:8800/hec/` when the Compose service is running. It includes:

- Officer sign-in using a provisioned `HEC_OFFICER` demo API key.
- University recognition register with reasoned suspension and reinstatement.
- Campus application queue with approval/rejection and ongoing status controls.
- Campus-specific programme recognition decisions, expiry display, suspension and reinstatement.
- University-issued credential oversight and a separate HEC degree-attestation queue. Universities verify their own source records; HEC decides attestation applications separately.
- HEC governance audit trail.
- A dedicated Deeni Asnad equivalence queue for Shahadatul Alia and Almiya with reasoned HEC officer decisions and prerequisite/documentary evidence summaries.

Portal assets are packaged in the same container as the API. The browser stores the demo key in tab-scoped `sessionStorage`; sign out clears it. HEC-only list endpoints return institution, credential and audit data with student references excluded. The HEC portal is an administrative browser application and is not published as an X-Road consumer service. X-Road continues to expose only the separate public credential-verification operation described below.

## X-Road provider integration

The service joins the repository's X-Road network in Compose and exposes a narrow OpenAPI 3 description at `/xroad/openapi.json`. The descriptor publishes only `GET /api/v1/education/credentials/{credential_id}/public-verification`; private student, enrollment, credential issuance, HEC, IBCC, and audit operations are deliberately excluded.

Suggested local provider subsystem: `TEST/GOV/PK-DEMO-FEDERAL/EDUCATION-REGISTRY`, hosted on SS1 with service code `EducationRegistry`. Import `http://pakgov-synthetic-education-registry:8000/xroad/openapi.json` in SS1. The service URL defaults to `http://pakgov-synthetic-education-registry:8000` and can be overridden with `EDUCATION_XROAD_SERVICE_URL`. The local API remains available at `http://localhost:8800` for isolated development.

After the X-Road administrator registers the member/subsystem, completes certificates and trust configuration, imports/enables the service, and approves the consumer ACL, consumers can call the public verification operation through SS2. See [`docs/xroad-bootstrap.md`](../../../docs/xroad-bootstrap.md) for the exact onboarding sequence and client-proxy example.

This is transport/service-description wiring only. It does not auto-register X-Road members, create certificates, configure ACLs, or establish a production trust domain. X-Road access controls apply to the published public verification operation; private registry operations continue to require the local demo bearer-key authentication. All data remains synthetic.

## School registrar workspace

The school registrar portal is served at `http://localhost:8800/school/`. A recognized, institution-bound `SCHOOL_REGISTRAR` key can register synthetic student references, create school-owned enrolments (Primary, Middle, Matric or Intermediate), and record class progression, attendance summary and transfer events. The portal's student and enrolment registers are restricted to the authenticated school; it cannot browse other schools' students. Synthetic-only identifiers are required, and no CNIC/B-Form data is collected.

| Method | Endpoint | Access |
|---|---|---|
| GET | `/api/v1/education/school/students` | Owning `SCHOOL_REGISTRAR` school |
| GET | `/api/v1/education/school/enrollments` | Owning `SCHOOL_REGISTRAR` school |

## Examination board workspaces

The board officer portal is served at `http://localhost:8800/board/`. A recognized, institution-bound `BOARD_OFFICER` key can register synthetic Matric/Intermediate enrolments for a BISE/FBISE or DAE/D.Com technical enrolments for BBTE. A recognized, institution-bound `MADRASA_BOARD_OFFICER` key can register Wifaq's own Deeni examination enrolments. Each issuer can issue only credential types belonging to its institution and list only its own source records. Board credential listings omit student identifiers. Issued credentials remain `PENDING` until an authorized officer of the issuing board verifies the source record against that board's own examination register. The board portal provides this issuer-verification action. IBCC later handles its own attestation/equivalence remit and cannot alter the board's source-verification decision. The portal does not let boards view another board's records. Assets are packaged in the API container and use tab-scoped session storage for the demo key.

| Method | Endpoint | Access |
|---|---|---|
| GET | `/api/v1/education/board/enrollments` | Owning `BOARD_OFFICER` BISE/FBISE/BBTE or `MADRASA_BOARD_OFFICER` Wifaq |
| GET | `/api/v1/education/board/credentials` | Owning `BOARD_OFFICER` BISE/FBISE/BBTE or `MADRASA_BOARD_OFFICER` Wifaq |

## National education authority directory

The shared landing page is served at `http://localhost:8800/national-education/`. It links to the HEC, university registrar and IBCC role-specific workspaces, explains their separate mandates, and displays the live registry health endpoint status. It intentionally does not aggregate protected records or imply that one authority can see or decide another authority's records. Each workspace still requires its own role-authorized API key.

## University registrar and IBCC administration frontends

The same API container serves two additional role-specific browser workspaces:

- University registrar: `http://localhost:8800/university-registrar/` — synthetic student registration, university enrolment (subject to HEC campus/program approval), semester results, graduation assessment, transcript/degree/diploma issuance, and semester history. Operations are bound to the university in the registrar API key.
- IBCC officer: `http://localhost:8800/ibcc/` — review pending equivalence applications and separate attestation applications, recording reasoned decisions. BISE remains responsible for verifying its own original source records.
- School registrar: `http://localhost:8800/school/` — register synthetic students, create school enrolments and record progression events for the authenticated school only.
- BISE board officer: `http://localhost:8800/board/` — register examination enrolments and issue Matric/Intermediate credentials for the authenticated board only. The API enforces IBCC's issuer remit.

Both portals use tab-scoped session storage for the demo API key and clear it on sign-out. Registrar operations call existing university-owned API routes; IBCC decisions call the separate IBCC attestation/equivalence case routes. Issuer-only verification is unavailable to IBCC officers. The browser interfaces do not expand either authority's backend permissions. The registrar workspace requires a recognized university-bound `UNIVERSITY_REGISTRAR` key; the IBCC workspace requires an `IBCC_OFFICER` key. These remain synthetic demonstrations, not official institutional services.

## Balochistan governance boundaries — first provincial implementation

See [the Balochistan governance boundary reference](../../../docs/balochistan-education-governance.md) for the statutory references, role boundaries and production limitations.

The Balochistan pilot models the provincial school-administration chain without treating the national registry as a provincial owner. See [the detailed governance boundary reference](../../../docs/balochistan-education-governance.md).

- **School Education Department, Government of Balochistan:** provincial policy, planning, administration and regulation for school education. The Directorate portal is an operational oversight interface, not a replacement for the Department's secretariat or statutory powers.
- **Directorate of Schools Balochistan:** province-wide oversight of government/public schools in this pilot, aggregate monitoring and delegated school-staff account administration. Its dashboard must not expose individual student profiles or mutate school-owned academic records.
- **District Education Offices (DEOs):** `BALOCHISTAN_DEO` accounts are bound to a registered `DISTRICT_EDUCATION_OFFICE` institution. Their read and school-staff provisioning scope is limited to the district assigned in `education_institution_scopes`.
- **Government schools:** `SCHOOL` institutions are the public-school scope for this pilot. School registrars own admissions, enrollment, attendance/progression and transfer events for their own institution.
- **Private schools:** intentionally not represented as government `SCHOOL` institutions. A private-school registration/regulatory authority and its applicable legal instruments must be confirmed before adding a separate private-school regulator role or portal.
- **BBISE Quetta:** a distinct autonomous examination authority. It owns SSC/HSSC examination registration, assessment, results, certificates, affiliation and verification of its own source records.
- **BBTE Quetta:** a separate technical-board authority. This pilot supports only BBTE-issued synthetic DAE and D.Com diplomas, verified by a BBTE-bound `BOARD_OFFICER`. Eligible credentials can be submitted to IBCC for separate attestation; this does not automatically confer equivalence. Neither board is a Directorate department or subordinate data custodian.
- **IBCC:** national coordination, secondary/higher-secondary attestation and equivalence. It does not verify a BISE's source register on the board's behalf.
- **Universities and HEC:** universities own and verify their transcripts/degrees. HEC's recognition/quality oversight and degree-attestation decisions are separate from issuer verification.

### Balochistan district scope provisioning

`NATIONAL_ADMIN` provisions synthetic division/district/tehsil metadata through `POST /api/v1/education/institution-scopes` for Balochistan `SCHOOL` and `DISTRICT_EDUCATION_OFFICE` institutions. A DEO institution must have a district scope before a `BALOCHISTAN_DEO` account can use district routes. `GET /api/v1/education/deo/balochistan/schools` returns only schools assigned to the authenticated DEO's district. Directorate province-wide school lists include available division/district/tehsil metadata but continue to expose aggregate counts only.

This is a demonstrator authorization model, not a legal delegation instrument. Production onboarding must validate the current official district/DEO organogram and written delegation for every role. The registry must not infer a school's district or DEO assignment from its name or user-supplied claim.

### Credential responsibility model

1. The issuing BISE verifies an SSC/HSSC credential, or BBTE verifies its supported DAE/D.Com diploma, against its own register using its institution-bound `BOARD_OFFICER`.
2. The issuing university verifies its transcript/degree against its own academic record using `UNIVERSITY_REGISTRAR`.
3. A student may then submit a distinct IBCC attestation or equivalence application for an eligible board credential. IBCC decides those applications under its mandate.
4. A student may submit a distinct HEC degree-attestation application for an eligible university credential. HEC makes the attestation decision after issuer verification.
5. Issuer verification, IBCC attestation, IBCC equivalence and HEC degree attestation are separately recorded. Revoking an underlying credential or an IBCC prerequisite invalidates linked pending/approved IBCC and HEC Deeni cases without deleting their audit history.

This implementation remains synthetic-only. It does not assert that every BISE document requires IBCC attestation, that every HSSC qualification needs an equivalence case, or that every university programme requires an individual HEC programme approval. Professional accreditation councils and their distinct statutory scopes are not yet modeled.

## Production gates — not implemented

This service is a starting demonstrator, not production-ready. Before real data or government connectivity: formal legal mandate and data-sharing agreements; privacy impact assessment and retention policy; institution onboarding and authoritative recognition registries; robust OIDC/mTLS service identity and X-Road member/service ACL integration; per-institution database isolation or row-level authorization; student/guardian consent and access delegation; immutable/WORM audit storage; cryptographic issuer signatures and key rotation; formal credential schemas and revocation/correction workflows; Alembic migrations; backups, monitoring, incident response, penetration testing, and independent security review. The current `create_all` startup is demo-only and must be replaced by reviewed migrations. The API-key header mechanism is a local development shim, not production authentication.


## Directorate of Schools Balochistan

The provincial Directorate workspace source now lives at `apps/provincial/balochistan/directorate-portal/`, alongside the Balochistan provincial applications. The education-registry API serves it at `http://localhost:8800/directorate-balochistan/`; its Docker build uses the repository root as context so the federal API image can package this provincial frontend without duplicating its source. A separately provisioned `BALOCHISTAN_DIRECTORATE` officer key can view the Balochistan school directory and province-level aggregate counts (registered schools, recognition status, unique enrolled students and active enrolments). Directorate endpoints are province-filtered and return no individual student profiles. School staff continue to sign in through the School Registrar portal at `/school/`; provision each staff member with their own API key bound to their own school institution ID and the `SCHOOL_REGISTRAR` role. The server enforces institution ownership on school registers and writes, so a staff member cannot switch a browser field to access another school. In addition to legacy environment-configured keys, the API now supports database-backed individual school staff accounts. A `NATIONAL_ADMIN` can provision a registrar for any recognized school; a `BALOCHISTAN_DIRECTORATE` can provision only for recognized Balochistan schools. Each account receives a randomly generated bearer key returned once at creation; only its SHA-256 hash is stored. Administrators can list account metadata (never keys) and revoke an account. Revocation is checked during authentication. The API does not yet provide a staff-facing account-management UI, identity proofing, MFA, expiry/rotation workflow, or recovery of a lost key. Production rollout requires those controls and independent security review. The registry now distinguishes `SCHOOL` (government/public school scope) from `PRIVATE_SCHOOL` (reserved, not yet onboarded to any regulator portal). The Directorate and DEO queries include only `SCHOOL`; private-school institutions are excluded and cannot use the government School Registrar workflow. Production onboarding still requires a formally validated private-school regulator, statutory authority and approved scope before private-school services are enabled.

| Method | Endpoint | Access |
|---|---|---|
| GET | `/api/v1/education/directorate/balochistan/summary` | `BALOCHISTAN_DIRECTORATE` |
| GET | `/api/v1/education/directorate/balochistan/schools` | `BALOCHISTAN_DIRECTORATE` |
| GET | `/api/v1/education/school/student-lookup/{student_ref}` | `SCHOOL_REGISTRAR` (authenticated school; existence-only response) |
| POST | `/api/v1/education/staff-accounts/school` | `NATIONAL_ADMIN`; `BALOCHISTAN_DIRECTORATE` (province); `BALOCHISTAN_DEO` (assigned district) |
| GET | `/api/v1/education/staff-accounts/school?institution_id={id}` | `NATIONAL_ADMIN`; `BALOCHISTAN_DIRECTORATE` (province); `BALOCHISTAN_DEO` (assigned district) |
| POST | `/api/v1/education/staff-accounts/school/{staff_id}/revoke` | `NATIONAL_ADMIN`; `BALOCHISTAN_DIRECTORATE` (province); `BALOCHISTAN_DEO` (assigned district) |

The national student reference is the persistent join key across school, board and university records. It must be allocated once by the authorized identity/registry process and retained when a learner transfers schools or progresses to higher education; institutions add their own enrolment records against that same reference rather than issuing a new student identity. At first school registration, the API now generates a globally unique opaque synthetic student reference and identity-subject reference when those fields are left blank. The generated student reference is returned to staff and must be reused for every transfer and later board/university enrolment; subsequent enrolments reference the existing student rather than creating a new identity. This is a prototype allocator, not a production-grade national identity-proofing or deduplication service.


For student transfers, the School Registrar portal now includes an exact-reference lookup. It returns only the supplied synthetic student reference and an existence boolean, without returning a name, previous institution or academic history. After a positive match, staff use that same reference in the normal enrolment form; the new enrolment attaches to the existing student row rather than creating a second identity. The lookup is audit-logged.


## HEC scholarship announcements and geographic quotas

The HEC workspace links to `/scholarships/`. HEC officers can create draft scholarship announcements, define eligible provinces, optional district-code quotas, closing dates and the accepted certificate categories (`LOCAL`, `DOMICILE`), then publish them. Students see currently published opportunities and submit an application with explicit consent to provincial verification. Eligibility uses only the province, district code, certificate type and validity returned by the issuing provincial service; student-entered geography is not used. District codes must come from the authoritative provincial directory. Empty province/district scopes mean all provinces/districts respectively.

The API is under `/api/v1/education/hec/scholarships`. HEC officers create announcements with `POST` and publish with `POST /{scholarship_id}/publish`; students list open announcements with `GET`, apply with `POST /{scholarship_id}/applications`, and view their own applications with `GET /applications/mine`. HEC officers can review applications with `GET /{scholarship_id}/applications` and read scholarship audit events with `GET /audit`. The HEC service sends the certificate number transiently to the provincial verifier but does not persist it, and never collects a CNIC number. The authenticated student identity subject reference is loaded from the student record server-side and matched by the provincial source to its identity-verification reference. HEC list views receive only verification status, certificate type, province and district. The HEC audit endpoint is `GET /api/v1/education/hec/scholarships/audit`.

Provincial verification is fail-closed. Configure `HEC_DOMICILE_XROAD_PROVIDERS` as a JSON object keyed by province code, with each value containing the provider `url` (the X-Road consumer-side service endpoint) and `client_id` (the HEC X-Road subsystem identifier), for example `{"BALOCHISTAN":{"url":"https://xroad-consumer.example/REST/BA/DOMICILE/verify","client_id":"PAKISTAN-FUTURE/FED/HEC/SCHOLARSHIPS"}}`. The Balochistan provider exposes `POST /api/v1/balochistan/domicile/xroad/verify`; its HEC subsystem must also be included in `BALOCHISTAN_CIVIL_XROAD_ALLOWED_CLIENTS`. Other provinces must implement the same minimal verification contract, including matching the shared trusted identity subject reference, and be formally onboarded before their provider entry is enabled. No live provincial or HEC system is connected in this synthetic demonstrator.

The scholarship workflow does not replace academic, age, income, merit, quota-allocation, admission or other programme-specific eligibility checks. Those criteria must be defined and assessed separately under each approved scholarship policy. Production requires formal HEC and provincial authority agreements, legal basis and consent review, trusted X-Road Security Server configuration, district-code governance, independent security testing and privacy impact assessment.


## National Jobs Portal — employer recruitment and citizen education verification

The synthetic National Jobs Portal frontend now lives at `apps/federal/national-jobs-portal/`, is served at `/national-jobs/`, and exposes its API under `/api/v1/national-jobs` (the API router remains in this service for its existing education-verification integration). It is an independent project demonstrator, not the official Government of Pakistan National Jobs Portal and is not connected to NITB/NJP. Pakistan already has an official NJP; its published employer onboarding instructions require government departments to apply officially to NITB. This project does not alter that service.

### Employer onboarding and vacancy publication

- Provision an employer representative with the `JOB_EMPLOYER` role. The representative submits an onboarding application with the organisation's legal name, type, establishment/registration reference, official domain and parent ministry/department.
- Supported public-sector types are `GOVERNMENT_DEPARTMENT`, `MINISTRY`, `AUTHORITY` and `STATUTORY_BODY`. All accounts begin as `PENDING`; a `NATIONAL_ADMIN` must approve, reject or suspend each employer before posting is permitted.
- Private companies (`PRIVATE_COMPANY`) are disabled by default. A `NATIONAL_ADMIN` must explicitly enable private-employer access with `PUT /api/v1/national-jobs/admin/settings/private-employers`, and then separately approve each company account. Disabling the setting hides their vacancies and blocks posting.
- Approved employers create vacancy drafts with title, service/employment type, pay scale, number of posts, description, qualification/experience criteria, duty station, closing date and structured quota rules. The employer publishes its own draft. Only published, unexpired vacancies from approved employers are publicly listed.
- Quota rules are explicit and seat-counted: `OPEN_MERIT`, `PROVINCE`, `DISTRICT`, `LOCAL`, `DOMICILE`, `WOMEN`, `MINORITY` and `DISABILITY`. Province and district codes must be validated against official directories before production. Local and Domicile are separate categories; a quota must explicitly state which certificate type it accepts. The combined seats declared in quota rules cannot exceed the number of posts.

### API routes

| Method | Endpoint | Access |
|---|---|---|
| GET | `/api/v1/national-jobs/session` | `JOB_EMPLOYER`, `CITIZEN`, `NATIONAL_ADMIN` |
| POST | `/api/v1/national-jobs/employers/onboarding` | `JOB_EMPLOYER` |
| GET | `/api/v1/national-jobs/employers/mine` | `JOB_EMPLOYER` |
| GET | `/api/v1/national-jobs/admin/employers` | `NATIONAL_ADMIN` |
| POST | `/api/v1/national-jobs/admin/employers/{employer_id}/decision` | `NATIONAL_ADMIN` |
| PUT | `/api/v1/national-jobs/admin/settings/private-employers` | `NATIONAL_ADMIN` |
| POST | `/api/v1/national-jobs/jobs` | Approved `JOB_EMPLOYER` |
| GET | `/api/v1/national-jobs/employers/jobs` | Approved `JOB_EMPLOYER` |
| POST | `/api/v1/national-jobs/jobs/{job_id}/publish` | Owning approved `JOB_EMPLOYER` |
| GET | `/api/v1/national-jobs/jobs` | Public |
| GET | `/api/v1/national-jobs/jobs/{job_id}` | Public |
| POST | `/api/v1/national-jobs/jobs/{job_id}/applications` | `CITIZEN` |
| GET | `/api/v1/national-jobs/applications/mine` | `CITIZEN` |
| POST | `/api/v1/national-jobs/applications/{application_id}/verify-education` | Owning `CITIZEN`, explicit consent |
| GET | `/api/v1/national-jobs/jobs/{job_id}/applications` | Owning approved `JOB_EMPLOYER` |

### One-action education verification

Any authenticated `CITIZEN` account with a trusted, pseudonymous `identity_subject_ref` can apply; no student enrolment or student-registry record is required. The citizen submits an application first, then explicitly consents to one action that calls the configured IBCC and HEC X-Road consumer endpoints with the citizen identity subject reference, selected credential references, the stated recruitment purpose and a consent reference. The result is stored as minimum credential metadata and the verification outcome; the portal does not request or store CNIC, document images or full identity records. Recruiters can see the verification outcome and the limited credential summary for applicants to their own vacancy only.

Configure `JOB_EDUCATION_XROAD_PROVIDERS` as a JSON object with independent `IBCC` and `HEC` entries, each containing an HTTPS consumer-side `url` and the HEC/NJP consumer `client_id`. Missing, unavailable or invalid providers return an unverified/partial result; the system never treats an unavailable authority as verified. The expected service contract is in [national-jobs-education-verification.openapi.json](../../../xroad/contracts/national-jobs-education-verification.openapi.json). Each authority's actual member subsystem, service code, X-Road Security Server ACL, mTLS and response schema must be agreed and configured by the authority.

**Authority boundaries matter:** IBCC's published verification guidance is limited to IBCC-issued equivalence certificates and IBCC-attested documents, with specific requirements for manual third-party requests. HEC's degree-attestation workflow includes verification by the awarding university before HEC's final attestation decision. This demonstrator's dual-provider call is therefore an integration contract only; it does not imply that either authority currently offers or has approved a general-purpose real-time API for all recruitment credentials. The issuing board/university remains the source of truth for its original academic records. The IBCC and HEC providers must each enforce their legal remit and return `NOT_IN_REMIT` when a credential is outside it.

### Production limitations

- No live NJP/NITB, IBCC, HEC, university, board, NADRA or provincial X-Road service is connected. The demo only calls operator-configured HTTPS endpoints; none are configured by default.
- The current quota rules are published and validated structurally, but they do not automatically adjudicate a candidate's domicile/local quota entitlement. Production must connect each issuing provincial authority's certificate verification service, map official district codes, and define each recruiting body's statutory quota policy before any quota eligibility decision is automated.
- Recruitment screening, shortlisting, test/interview scheduling, merit lists, appointment approvals, grievance/appeal, document retention and employer-specific statutory rules are not yet implemented.
- Employer onboarding is a synthetic approval workflow, not legal verification of an organisation's establishment or delegated recruitment powers. Portal administration must validate authority, official domains, recruitment mandate and signatory delegation independently.
- The existing service's `NATIONAL_ADMIN` role controls the demonstrator's private-company switch. Production requires a separate portal governance policy, audit separation and multi-person approval for enabling private employers.
- Production requires approved legal basis and consent wording, purpose limitation, privacy impact assessment, retention/deletion schedule, security testing, formal X-Road member/service registration, signed credentials, audited migrations, MFA, immutable audit storage, operational support and incident response.

The official portal's employer process and authority verification limits should be checked against the live authority instructions before onboarding or integration: https://www.njp.gov.pk/about, https://www.njp.gov.pk/employer-account-creation, https://ibcc.edu.pk/verification/, and https://www.hec.gov.pk/english/services/students/DAS/Pages/Degree-Attestation.aspx.


## Unified Admissions & Scholarships Portal

The shared discovery portal is served at `/admissions/`. It consolidates public notices for HEC scholarships, university admissions, provincial directorate admissions, BISE registrations, MDCAT and HEC tests. The existing authority workspaces remain independently operated at `/scholarships/`, `/university-registrar/`, `/directorate-balochistan/` and `/board/`; the central portal links applicants to those source workflows.

The public feed is `GET /api/v1/education/hec/scholarships/public-feed`. It returns only published, unexpired announcement metadata and the existing published HEC scholarship notices. It never returns applications, student references, eligibility decisions or private authority records.

An authorised authority can publish its own notice using `POST /api/v1/education/hec/scholarships/announcements` with its own bearer API key. The category-to-role boundary is enforced server-side:

- `HEC_OFFICER`: HEC scholarships and HEC tests
- `UNIVERSITY_REGISTRAR`: university admissions
- `BALOCHISTAN_DIRECTORATE` or `DIRECTORATE_OFFICER`: Directorate admissions
- `BOARD_OFFICER`: BISE registration
- `MDCAT_AUTHORITY`: MDCAT announcements

Announcements require a title and summary; opening/closing dates and authority/application links are optional. Links must be HTTPS or local absolute paths. Closing time must follow opening time. Only the publishing authority can create notices under its allowed categories. The central portal does not accept applications, register candidates, collect fees, conduct tests, generate merit lists or make admission/scholarship decisions.

Production onboarding must provision separate least-privilege credentials for each authority and confirm official source links, announcement ownership, retention, audit, accessibility, privacy and security requirements. The demo is not an official government portal and must not be presented as a live integration until each authority is formally onboarded.
