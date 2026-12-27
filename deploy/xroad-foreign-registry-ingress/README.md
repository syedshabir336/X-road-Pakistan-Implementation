# Foreign-national registry X-Road ingress

This profile isolates the provider API behind an mTLS ingress. The API has no host port and is attached only to the internal `foreign-registry-backend` network. Nginx is attached to that backend and the X-Road network. SS3 is attached only to the X-Road network. SS3 must call the ingress over HTTPS; the ingress validates the SS3 client certificate and injects a private token which the API checks in constant time.

## Required operator-provisioned files

Create `secrets/foreign-registry-xroad-ingress/` outside version control:

- `foreign-registry-provider.crt`: ingress TLS server certificate with SAN `foreign-national-xroad-ingress`.
- `foreign-registry-provider.key`: matching private key.
- `security-server-client-ca.pem`: dedicated CA used to validate the SS3 internal TLS client certificate.

Generate the SS3 internal TLS key and CSR from SS3's key management, have the dedicated CA issue a client-auth certificate, and import the issued certificate into SS3. Do not copy the private key out of SS3. Configure SS3's provider information-system URL as `https://foreign-national-xroad-ingress:8443` and trust the ingress server certificate in SS3. Configure the published REST service description from `xroad/contracts/foreign-national-registry.openapi.json`.

Set a high-entropy `FOREIGN_REGISTRY_INGRESS_TOKEN` in an untracked .env. The API and Nginx receive the same value. Compose refuses to start the ingress without the token and certificate files.

## Start

```bash
docker compose --profile xroad-foreign-registry up --build -d foreign-national-registry-api foreign-national-xroad-ingress ss3
```

Then register the proposed provider member/subsystem, import and publish the REST service, and grant the health identity consumer exact operation-level ACLs. Configure SS2 as the consumer Security Server and use the documented SS2 URLs in the NHI service. A running container is not proof of X-Road member registration or a successful end-to-end call.

The API accepts requests only after mTLS ingress authentication, validates the X-Road client identifier against its allow-list, and records correlation/audit events. The private token binds the proxy-to-application hop; it is not an X-Road credential.
