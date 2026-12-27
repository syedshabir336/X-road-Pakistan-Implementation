# Education X-Road ingress — development profile

This directory contains a deliberately narrow TLS ingress for the standalone
education provider. It is not enabled by the default Compose profile.

## Trust boundary

- The education API has no published host port and is attached only to the
  internal `education-provider-backend` network.
- The ingress is attached to the X-Road network and that internal backend.
- The dedicated education Security Server (SS4) is attached only to the X-Road
  network. It can reach the ingress, but cannot address the education API
  container directly.
- Nginx requires mutual TLS and validates the connecting Security Server's
  client certificate against a dedicated CA file.
- Nginx overwrites `X-Trusted-Ingress-Token` with a deployment secret. The API
  compares that token in constant time before creating trusted caller context.
  The token is not an X-Road credential; it binds the private proxy-to-app hop.
- Nginx forwards the X-Road protocol client/service identifiers only after the
  mTLS check. The application independently checks the exact service and its
  local consumer allow-list, operation, purpose, and one-record scope.

## Required operator-provisioned files

Create `secrets/education-xroad-ingress/` outside version control with:

- `education-provider.crt`: TLS server certificate whose SAN matches the
  service address configured in SS4.
- `education-provider.key`: matching private key, readable only by the
  ingress process.
- `security-server-client-ca.pem`: dedicated CA certificate used to validate
  the SS4 client certificate. Do not use a broad public or unrelated CA.

Issue a client certificate to SS4 from this dedicated CA and configure SS4's
provider-service connection to present it. Configure the provider service URL
to the ingress host and TLS port, and register the matching service
description/ACL in the X-Road management plane. These steps are operator
actions; this repository does not create or install certificates.

Generate a high-entropy shared token and set the same value as
`EDUCATION_XROAD_INGRESS_TOKEN` for the API and ingress. Keep it in a local
secret store or untracked `.env`, never in Git. The Compose startup command
refuses to start the ingress when the token or certificate files are missing.

## Start

After provisioning the certificates and token, start the dedicated profile:

```bash
docker compose --profile xroad-education-ingress up --build education-registry-api education-xroad-ingress ss4
```

The profile exposes only SS4's local management/client ports on loopback. The
education API is not published to the host. The ingress has no host port; the
Security Server reaches it over the private Docker X-Road network.

Without the profile and operator-provisioned trust material, the education
endpoint remains fail-closed. The default local application mode is for
synthetic domain workflow development, not X-Road transport testing.

## Limits

This is a deployment pattern that still requires a real end-to-end test with
the selected X-Road Security Server version and its supported service-provider
TLS configuration. The X-Road client identifier is protocol metadata supplied
by the authenticated Security Server; the API's local allow-list remains the
authorization authority. mTLS proves the connecting Security Server endpoint,
not the citizen's identity, institutional authority, or legal basis for data
disclosure. Use synthetic data only.
