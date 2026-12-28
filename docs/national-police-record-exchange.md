# National police-record exchange — architecture baseline

**Status:** Proposed synthetic-only design. Not approved for production.

## Decision and agency boundaries

Create a federated exchange among proposed FIA, NCCIA, Islamabad Police, and Balochistan Police X-Road members. Each agency remains authoritative custodian of records it creates. Each agency publishes and consumes a common versioned contract through its own Security Server. There is no central criminal-record database or automatic replication.

The member identifiers are placeholders, not registered X-Road members. The repository does not claim these agencies currently use or are connected to this X-Road instance. Each agency must confirm its legal identity, member class, subsystem, service owner, controller role, and authority to disclose before onboarding.

## Records and meaning

The exchange distinguishes FIR metadata, allegation summaries, investigation status, arrest status, warrant status, and court disposition. A police source cannot infer a court outcome. Registered, under investigation, cancelled by competent authority, challan submitted, under trial, acquitted, convicted, and disposed remain distinct source-attributed states. Corrections create superseding versions.

Party roles are explicit: complainant, accused, suspect, witness, victim, or other. Party references are opaque and agency-scoped, not CNICs or universal person identifiers. The initial contract excludes CNICs, biometrics, private addresses, contact data, and identity-document images. An FIR or allegation is not proof of guilt; arrest and investigation are not convictions.

## Disclosure workflow

1. An authenticated user selects one exact FIR reference with issuing agency, station code, and year. No person-wide search endpoint exists.
2. The requesting agency resolves officer identity, active appointment, role, organisation, and case assignment from trusted identity data.
3. The request carries agency case reference, purpose, requested record classes and fields, reason, and a legal-authority reference such as an applicable court order, warrant, statutory power, or approved assistance instrument.
4. The source provider validates trusted X-Road ingress, consumer allow-list, officer appointment, purpose, case context, legal authority, jurisdiction, and field-level scope.
5. An authorised source-agency disclosure officer records a reasoned approve, partial approval, or denial. The receiving agency cannot self-approve.
6. Only the minimum approved fields are released after a second access check. Denials/not-found responses must not enable record enumeration.
7. Both agencies audit member/service, actor, purpose, case, legal authority, source record, fields requested/approved, decision, correlation reference, timestamp, and outcome. Audit failure blocks disclosure.
8. Corrections and revocations are versioned and linked to prior disclosures.

## Prohibited patterns

No person-wide criminal-history search, fuzzy matching, name/CNIC enumeration, bulk export, scraping, direct database access, or onward disclosure without separate legal authority. X-Road membership and a generic law-enforcement purpose are insufficient. No automated risk scoring, watchlisting, adverse decision, or guilt inference from FIRs, allegations, arrests, or investigations.

## Privacy, due process and release gates

Before live data use, agencies must approve controller/processor roles, lawful bases, notices and correction routes, retention, legal holds, sealed/expunged/cancelled records, juvenile records, protected witnesses and victims, informants, court confidentiality, onward disclosure, breach response, and data residency.

Production is blocked pending agency-specific legal opinions, signed data-sharing instruments, privacy impact assessment and threat model, appointment-backed officer identity with MFA/revocation, provider-side field-level authorisation, independent tamper-evident audit, approved record lifecycle rules, penetration testing, registered X-Road members and Security Servers, conformance tests, operational acceptance, and written agency go-live approvals.

## Implementation status

This increment defines proposed member placeholders, a synthetic OpenAPI contract, and a draft access policy only. It does not implement police databases, officer authentication, legal-authority verification, source-agency review, persistence, production audit, or live X-Road connectivity. Never enter real FIRs, CNICs, allegations, evidence, warrants, court records, or personal data into the prototype.
