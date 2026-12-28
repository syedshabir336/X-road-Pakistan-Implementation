# Islamabad Police Officer Portal — UI prototype

Static browser-only prototype for the internal officer workspace.

## Status and safety

- Not an official police system and not authorized for operational use.
- No staff login, MFA, API, database, case management, assignment, or audit persistence.
- The sample records and all dashboard counts are fictional.
- Button actions modify only in-memory browser state and reset on reload.
- Never enter real case details, identity information or evidence.

## Run locally

```bash
python -m http.server 8080
```

Open `http://localhost:8080`.

## Production requirements

Before connecting to agency systems, implement independently assessed OIDC authentication, MFA, server-side role and organizational-scope authorization, object-level checks, immutable audit events, secure document/evidence services, supervisor controls, and agency-approved workflow policies. UI visibility is not an authorization boundary.