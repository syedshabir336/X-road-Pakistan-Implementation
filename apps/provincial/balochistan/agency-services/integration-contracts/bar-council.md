# Balochistan Bar Council contract proposal

**Provider:** Balochistan Bar Council. **Consumer:** separately authorised enrolment portal and lawyer verification client.

## Proposed operations
1. `submit_enrolment_application`: transmit Council-approved application fields and document references.
2. `get_enrolment_status`: return application status and outstanding requirements.
3. `verify_advocate`: verify a Council-issued enrolment identifier and return only approved public-roll attributes.
4. `submit_renewal` / `get_standing`: only if authorised by the Council's current rules and process.

## Required agency decisions
- Current enrolment classes, eligibility rules, training requirements, scrutiny and decision process.
- Official enrolment number format, authoritative roll and duplicate resolution.
- Renewal, good-standing, suspension, cancellation, restoration and disciplinary status semantics.
- Public directory fields and whether district/bar association filters are approved.
- Applicant identity and qualification verification providers, consent, retention and appeal procedures.

**Authority rule:** the Council's signed roll response is authoritative. A portal submission, prototype directory record or locally entered enrolment number is not proof of licence or good standing.
