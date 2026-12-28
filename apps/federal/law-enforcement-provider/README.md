# Agency-local law-enforcement X-Road provider

This is a shared implementation package deployed as **separate agency services**. Each deployment must have its own database, OIDC audience, X-Road member/subsystem, ingress and consumer allow-list.

## Supported deployment profiles

| Agency deployment | Profile | Agency code |
|---|---|---|
| FIA | `fia` | `FIA` |
| NCCIA | `nccia` | `NCCIA` |
| Islamabad Police | `police` | `ISLAMABAD_POLICE` |
| Punjab Police | `police` | `PUNJAB_POLICE` |
| Sindh Police | `police` | `SINDH_POLICE` |
| KP Police | `police` | `KP_POLICE` |
| Balochistan Police | `police` | `BALOCHISTAN_POLICE` |

The profile controls the domain record categories. Deployments are not a shared database: never point two agency instances at the same database.

## Local synthetic run

```bash
python -m venv .venv && . .venv/bin/activate
pip install -r requirements.txt
LAW_ENFORCEMENT_AGENCY=FIA \
LAW_ENFORCEMENT_PROFILE=fia \
LAW_ENFORCEMENT_ALLOW_SYNTHETIC_DEMO=true \
LAW_ENFORCEMENT_XROAD_CLIENT_AGENCY_MAP='{"NCCIA-TEST-SUBSYSTEM":"NCCIA"}' \
uvicorn app.main:app --reload
pytest -q
```

Synthetic mode seeds one fictional record and one explicit source-approved disclosure grant. The demo officer agency is configured with `LAW_ENFORCEMENT_DEMO_CONSUMER_AGENCY`; it must match the agency mapped to the trusted X-Road client. The Compose overlay provides per-provider defaults that can be overridden with the corresponding `*_DEMO_CONSUMER_AGENCY` variable. Never enable synthetic demo mode in staging or production.

## Compose security defaults

The optional Compose overlay now defaults synthetic demo mode to **off**. To run the deliberately fictional local demo, set `LAW_ENFORCEMENT_ALLOW_SYNTHETIC_DEMO=true` in a local, untracked `.env` file. Do not use that setting in staging or production. Starting the Security Server sidecars also requires a unique, locally managed `XROAD_TOKEN_PIN`; Compose intentionally fails rather than supplying a published default PIN. Never commit real secrets.

## X-Road integration

Publish `/xroad/openapi.json` from the agency's provider Security Server as an OpenAPI 3 REST service. Register the service under that agency's subsystem and grant consumer subsystem ACLs through the Security Server. The service expects the trusted ingress to inject `X-Road-Client` and the locally governed `X-Road-Purpose` header, stripping any caller-supplied copies. The API must not be directly exposed to the public Internet.

The request requires a signed-in, active, appointed officer (OIDC claims), a case reference, legal-authority reference, purpose, and requested fields. The source agency must have an active grant for that exact record, consumer agency and purpose. The application returns only source-approved fields and writes a digest-chained audit event. Duplicate or malformed requested fields are rejected.

### Source grant administration

The non-X-Road agency control plane provides:
- `POST /api/v1/admin/disclosure-grants` to create a scoped grant.
- `DELETE /api/v1/admin/disclosure-grants/{grant_id}` to revoke an active grant.

Both endpoints require a verified agency-issued OIDC token whose `agency` claim equals the provider agency and whose `roles` include `SOURCE_GRANT_ADMIN`. Grant creation validates the consumer agency, purpose vocabulary, record and field catalogue; active duplicate grants are rejected. Creation and revocation are appended to the same digest-linked audit chain. These endpoints are intentionally excluded from `/xroad/openapi.json`, and are disabled entirely when synthetic-demo mode is enabled. The current build still accepts an approval reference as an identifier; it does not verify that reference against a court, statute, or agency approval registry. Dual-control approval and production grant governance remain required.

A production deployment still needs WORM/independently administered audit retention.

## Security boundaries and known limitations

- Exact opaque record-reference lookup only. No name, CNIC, biometric, fuzzy, bulk, or person-wide search.
- Synthetic fixtures only. The code rejects non-synthetic records in this increment.
- No live FIA, NCCIA, police, immigration, court, NADRA or provincial database adapters.
- The legal-authority reference is recorded but **not independently verified** against a court or statutory source.
- Source-grant creation and revocation endpoints are implemented for agency-issued OIDC identities with the `SOURCE_GRANT_ADMIN` role; the current build only permits grants for synthetic records. Dual-control approval and integration with agency approval registries remain outstanding.
- Officer provisioning, MFA/revocation, privacy impact assessment, retention/correction, sealed/juvenile/protected records, penetration testing and operational acceptance remain release gates.
- Do not enter real personal, criminal, investigative, immigration, evidence or court data.

This is a development increment, not a government-approved or production-ready service.
