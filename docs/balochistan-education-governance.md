# Balochistan education governance boundary

Status: synthetic pilot architecture; not an official government system or legal delegation.

## Institutional ownership

| Actor | Responsibility represented in the pilot | Must not be treated as |
|---|---|---|
| Balochistan School Education Department | Provincial school-education policy, planning, administration and regulation | National owner of every student record |
| Directorate of Schools Balochistan | Province-wide operational oversight of government schools and aggregate monitoring | BISE, IBCC, HEC or a school registrar |
| District Education Office | District-level supervision and delegated administration | Province-wide Directorate or school source-record owner |
| Government school | Admissions, enrollment, class progression, attendance and transfers for its own students | Examination board |
| BBISE Quetta | SSC/HSSC examinations, affiliation, results, certificates and verification against its own source register | Directorate unit or IBCC office |
| Balochistan Board of Technical Education (BBTE) | Technical-board examinations and diplomas within its own statutory remit; issuer verification of its own records | BBISE or Directorate unit |
| IBCC | National secondary/higher-secondary coordination, attestation and equivalence | Issuing-board source-register verifier |
| University | Own admissions, academic record, transcripts and degrees; source verification | HEC |
| HEC | Higher-education recognition/quality oversight and degree attestation | Issuer of university degrees |

## Implementation rules

1. The national registry is an interoperability index and transport layer. It does not become the legal custodian of school, board or university source records.
2. Directorate access is province-scoped and aggregate by default. It cannot browse student profiles or edit school-owned records.
3. A `BALOCHISTAN_DEO` identity is bound to a `DISTRICT_EDUCATION_OFFICE` institution with a single provisioned district scope. Its school directory and school-staff administration are district-limited.
4. In this pilot, `SCHOOL` means a government/public school in Balochistan. Private-school registration is deliberately not inferred from this role. A separate private-school regulator must be added only after confirming the competent authority, current rules and delegation.
5. The issuing BISE verifies a BISE credential against its own register. IBCC attestation and equivalence are separate decisions and have separate case records.
6. The issuing university verifies its transcript/degree against its own academic records. HEC degree attestation is a separate decision and has a separate case record.
7. Revocation of an issuer credential invalidates linked attestation/equivalence cases, while preserving the audit trail.
8. BBISE and BBTE are distinct examination authorities. The pilot models BBISE SSC/HSSC credentials and a bounded BBTE technical pathway for DAE/D.Com diplomas. BBTE operators issue and verify only credentials linked to BBTE-owned technical enrollments. Eligible BBTE diplomas may enter a separate IBCC attestation case after issuer verification; this does not automatically grant equivalence. The technical pathway is synthetic and does not establish an official BBTE integration or decide real-world eligibility.
9. HEC recognition of an institution/campus/programme is not the same thing as professional accreditation by a statutory accreditation council. Those councils remain separate future integrations.

## Balochistan scope provisioning

- `NATIONAL_ADMIN` creates or updates an institution's synthetic division/district/tehsil scope using `POST /api/v1/education/institution-scopes`.
- `BALOCHISTAN_DIRECTORATE` can view the Balochistan government-school register and province-level aggregate counts.
- `BALOCHISTAN_DEO` must be provisioned against a recognized `DISTRICT_EDUCATION_OFFICE` institution with an assigned district.
- `GET /api/v1/education/deo/balochistan/schools` returns only `SCHOOL` institutions with the DEO's assigned district.
- DEO school-staff provisioning is rejected if the target school has no matching district scope or belongs to another district.

These are technical controls for a synthetic demonstrator. They do not themselves establish statutory authority, an employment relationship, an official district assignment or a lawful delegation. Before production, validate the current provincial organogram, district boundaries, DEO mandates, private-school regulatory arrangements and written delegations with the Government of Balochistan.

## Primary institutional references

- Government of Balochistan, Rules of Business — School Education Department functions, including administration/regulation of primary, elementary and secondary education, policy/planning, teacher development and related matters: https://balochistan.gov.pk/wp-content/uploads/2026/04/Balochistan-Government-Rules-of-Business-2012.pdf
- Balochistan Board of Intermediate and Secondary Education, Quetta — official institutional description of its autonomous province-wide examination, affiliation, assessment and certification remit: https://bbiseqta.edu.pk/Home/About
- BBISE Quetta — certificate verification service and verification against board records: https://bbiseqta.edu.pk/Service/verification
- IBCC Act 2023 functions — national board coordination, authentication, attestation and equivalence up to HSSC: https://ibcc.edu.pk/about-ibcc/functions/
- IBCC attestation rules — documents must be verified by the issuing board before IBCC attestation: https://ibcc.edu.pk/attestation/rules-for-attestation/
- IBCC equivalence — assessment and determination of local/foreign qualifications up to HSSC: https://ibcc.edu.pk/equivalence-intro/
- IBCC indigenous qualification FAQ — includes recognized technical-board diplomas, including Balochistan Board of Technical Education: https://ibcc.edu.pk/faqs/indigenous-faqs/
- HEC degree attestation — university/HEI verifies academic documents, followed by HEC scrutiny and issuance of e-attestation where requirements are met: https://www.hec.gov.pk/english/services/students/DAS/Pages/Degree-Attestation.aspx
- HEC recognized universities register: https://www.hec.gov.pk/english/universities/pages/recognised.aspx

## Important limitations

- The source references above describe institutional mandates and published procedures; they do not constitute legal advice or a full provincial organogram.
- The current district list and DEO reporting lines must be validated against current Balochistan notifications before seeding official institutions.
- The BBTE pilot supports only synthetic DAE and D.Com diplomas. Other technical awards, examination schemes, and IBCC equivalence pathways require separate rule validation before implementation.
- The pilot uses synthetic identifiers and synthetic records only. No live government systems or institutional databases are connected.
- The demo API-key mechanism is not production authentication. Production requires formal data-sharing agreements, approved legal basis, privacy/security review, strong identity and access management, signed credentials, retention controls and independent security assessment.