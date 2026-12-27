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
- `security-server-client-ca.pem`: the dedicated CA certificate used to
  validate SS4's internal TLS client certificate. Do not use a broad public
  or unrelated CA.

For SS4, use its X-Road **internal TLS key** for the client-authentication
certificate: generate/export a CSR from SS4's Security Server TLS key
management, have the dedicated CA issue the corresponding certificate with
client-auth usage, and import the issued certificate back into SS4. Do not
copy a private key out of the Security Server. Configure SS4 to use HTTPS for
the provider information-system URL and enable certificate verification by
adding the ingress server certificate to SS4's Information System TLS
certificate list. The X-Road Security Server User Guide documents the
provider-side HTTPS setting and certificate trust list; the REST Message
Protocol recommends mutual TLS between Security Servers and information
systems. These steps are operator actions; this repository does not create
or install certificates.

Official references:
- [X-Road Security Server User Guide — communication with service-provider information systems](https://docs.x-road.global/Manuals/ug-ss_x-road_6_security_server_user_guide.html)
- [X-Road REST Message Protocol — security](https://docs.x-road.global/Protocols/pr-rest_x-road_message_protocol_for_rest.html)
- [X-Road Security Server Sidecar Security Guide](https://docs.x-road.global/Sidecar/security_server_sidecar_security_guide.html)

Generate a high-entropy shared token and set the same value as
`EDUCATION_XROAD_INGRESS_TOKEN` for the API and ingress. Keep it in a local
secret store or untracked `.env`, never in Git. The Compose startup command
refuses to start the ingress when the token or certificate files are missing.

## Local preflight

After creating the untracked `.env` and provisioning the three files above, run the fail-closed local checks:

```bash
bash scripts/preflight_xroad_education.sh
```

The script checks required environment values, rejects the demonstration SS4 PIN, checks private-key file permissions, parses the certificate and CA, checks certificate validity and key matching, requires the ingress DNS SAN `education-xroad-ingress`, and validates the Compose model without printing the rendered configuration. It does not verify the certificate chain, client-auth EKU, revocation status, SS4 configuration, or a live TLS/X-Road transaction; those remain operator acceptance checks. It never creates certificates or changes trust.

## Start

Only after the preflight passes and the operator has reviewed the selected X-Road release, start the dedicated profile:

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
