# National Patient Portal

**Status: synthetic demonstration frontend. Not an official government service and not suitable for real patient information.**

A lightweight, responsive browser portal for the project's synthetic National Health Identity (NHI) and Health Information Exchange (HIE) APIs. It provides:

- Patient identity profile, NPI, masked document metadata, identity/visa status and linked systems.
- Consolidated clinical-record timeline.
- Organization/resource-scoped consent grants with patient-initiated revocation.
- Access history.
- Session-only token handling and explicit disconnect.

## Run with Docker

Build and run the portal on a Docker network that already contains the Compose services named `health-identity-registry` and `health-exchange-api`:

```bash
docker build -t synthetic-national-patient-portal .
docker run --rm --name patient-portal --network <your-compose-network> -p 8088:8080 synthetic-national-patient-portal
```

Open http://localhost:8088. The default API base paths `/identity` and `/exchange` are reverse-proxied by Nginx to the two internal services. For a custom environment, enter absolute API base URLs on the sign-in panel; the APIs must permit the portal origin through an appropriately configured CORS policy.

The portal can also be served as a static file from any HTTPS web server. Do not expose the internal API services publicly just to make the browser work; use a same-origin authenticated reverse proxy.

## Patient sign-in

The current backend exposes operator-provisioned demo bearer-token maps rather than OIDC. Obtain two patient tokens from the local operator:

- An NHI patient token mapping to the synthetic NPI for `GET /api/v1/me`.
- An HIE patient token mapping to the same NPI (or its registered patient crosswalk).

Enter the token values without the `Bearer ` prefix. The browser adds the authorization header. Tokens are held in JavaScript memory only, not localStorage or cookies, and are cleared on sign-out or tab close.

## API contract used

Identity service (default proxy prefix `/identity`):
- `GET /api/v1/me`

Health exchange service (default proxy prefix `/exchange`):
- `GET /api/v1/patients/{npi}/records`
- `GET /api/v1/patients/{npi}/consents`
- `POST /api/v1/patients/{npi}/consents/{consent_id}/revoke`
- `GET /api/v1/patients/{npi}/access-history`

The portal uses the NPI returned by the authenticated identity profile for every exchange request; it does not let the user type another patient's key. The backend remains authoritative for token-to-patient ownership checks. Revocation requires an explicit confirmation and is sent only to the patient's own NPI route.

## Security and production gaps

This is a UI client, not an authentication system. Demo tokens are static operator configuration, not verified identity proofing, OAuth/OIDC, MFA or phishing-resistant credentials. Production deployment requires a secure identity-provider flow, short-lived scoped tokens, CSRF protections if cookie sessions are introduced, strict CSP, TLS, rate limits, accessibility/usability testing, privacy impact assessment, legal authority, independent penetration testing, and clinical safety review. Do not put real patient data or real identity documents into this sandbox.

The portal displays only fields returned by the APIs; it does not request or store raw CNIC, passport, visa reference or other document numbers. Clinical data is rendered as escaped text and JSON, not interpreted as HTML.
