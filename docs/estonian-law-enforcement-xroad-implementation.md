# Estonian X-Road pattern: law-enforcement agency applications

**Status:** Development baseline. Synthetic data only. Not approved for production or connected to government systems.

## Scope

This increment establishes separate deployable service instances for FIA, NCCIA, Islamabad Police, Punjab Police, Sindh Police, KP Police and Balochistan Police. A common application package is used to avoid seven divergent codebases, but each instance has a separate database, agency identity, OIDC audience, X-Road member/subsystem, service ACL and operational owner.

## Estonia-aligned operating model

The implementation follows the X-tee/X-Road separation of concerns:

1. Central components manage member, subsystem and Security Server registration.
2. Each agency operates its own Security Server and information system.
3. Providers publish versioned REST/OpenAPI descriptions.
4. Consumers use provider services through their own Security Server.
5. Provider-side authorisation and data minimisation remain mandatory; X-Road transport security does not itself grant legal authority to see data.
6. Each agency remains authoritative for its records; there is no central police database.

The Security Server is not reimplemented here. The repository's NIIS X-Road containers remain the transport layer. Agency APIs are the information systems behind those servers.

## Agency service boundaries

| Provider | Profile | Initial domain services |
|---|---|---|
| FIA | fia | Inquiry, investigation and immigration-case references |
| NCCIA | nccia | Cybercrime complaint, investigation, digital-evidence reference, prosecution reference |
| Islamabad Police | police | FIR, police investigation, arrest/warrant status, court disposition |
| Punjab Police | police | Same police contract, Punjab-owned records |
| Sindh Police | police | Same police contract, Sindh-owned records |
| KP Police | police | Same police contract, KP-owned records |
| Balochistan Police | police | Same police contract, Balochistan-owned records |

These are initial service categories, not claims that the agencies use those exact internal record schemas. Each agency must approve mappings and meanings.

## First service contract

`POST /api/v1/records/{record_ref}/disclosure` requires:
- Exact agency-scoped opaque record reference.
- X-Road consumer subsystem identity.
- Purpose header and matching purpose in the request body.
- Authenticated active officer with an active appointment.
- Agency case reference.
- Legal-authority reference.
- Explicit requested fields.
- An active source-side grant for that record, consumer and purpose.

Only source-approved fields are returned. Every disclosure writes a digest-chained audit event. Source agencies can create and revoke grants through the agency-only control plane (`POST /api/v1/admin/disclosure-grants` and `DELETE /api/v1/admin/disclosure-grants/{grant_id}`). These operations require an OIDC identity whose agency matches the provider and whose roles include `SOURCE_GRANT_ADMIN`; they are disabled in demo mode and excluded from the X-Road service description. Grant changes are also added to the audit chain. In this development build, grant targets must still be synthetic and approval references are recorded but not independently verified.

## Onboarding per agency

1. Confirm statutory identity, member class/code, subsystem code and data-controller.
2. Deploy isolated API and database in agency-controlled infrastructure.
3. Deploy/register the agency's X-Road Security Server.
4. Install the approved trust anchor and register the Security Server.
5. Register the provider subsystem and publish `/xroad/openapi.json` as an OpenAPI 3 REST service.
6. Configure consumer ACLs by subsystem and service endpoint.
7. Configure ingress so client-supplied X-Road headers are stripped and only Security Server-authenticated headers are forwarded.
8. Configure agency OIDC issuer, JWKS, audience, MFA, appointment status, revocation and role claims.
9. Implement the agency's authoritative data adapter and source approval workflow.
10. Complete legal, privacy, security, conformance and operational acceptance before any live data.

## Explicitly pending

- Official member and subsystem registration, certificates, trust anchor and ACLs.
- Agency-specific production database adapters and data dictionaries.
- Verified court-order/statutory-authority integration; approval references are currently recorded, not independently verified.
- Dual-control grant approval and integration with agency approval registries (basic source-grant create/revoke endpoints are implemented, but currently synthetic-record-only).
- Record correction, cancellation, retention, legal hold, sealed and juvenile record rules.
- Independent WORM audit store, alerting, monitoring, backup and disaster recovery.
- Agency-specific user interfaces and case-management integration.
- Penetration tests, privacy impact assessment, legal approvals and written agency go-live approvals.

## Safety restrictions

No name/CNIC/biometric/person-wide search, fuzzy matching, bulk export, scraping, automatic watchlisting, risk scoring or adverse inference from an FIR/allegation/arrest. The sample record is synthetic and no real personal or criminal data may be entered.
