#!/usr/bin/env bash
# Fail-closed local preflight for the optional education SS4/mTLS profile.
# This validates local operator inputs only; it does not register X-Road members
# or prove trust-domain connectivity.
set -Eeuo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"

fail() { printf 'ERROR: %s\n' "$*" >&2; exit 1; }
note() { printf 'OK: %s\n' "$*"; }

command -v openssl >/dev/null 2>&1 || fail "openssl is required"
command -v docker >/dev/null 2>&1 || fail "docker is required"
docker compose version >/dev/null 2>&1 || fail "Docker Compose v2 is required"

ENV_FILE="${ENV_FILE:-$ROOT/.env}"
SECRET_DIR="${EDUCATION_XROAD_SECRET_DIR:-$ROOT/secrets/education-xroad-ingress}"

[[ -f "$ENV_FILE" ]] || fail "Missing .env. Copy .env.example and set deployment-specific values."
[[ -d "$SECRET_DIR" ]] || fail "Missing certificate directory: $SECRET_DIR"

# Read simple KEY=value entries without sourcing .env as shell code.
env_value() {
  local key="$1"
  awk -v key="$key" '
    /^[[:space:]]*#/ { next }
    {
      line=$0
      sub(/^[[:space:]]*/, "", line)
      if (index(line, key "=") == 1) {
        value=substr(line, length(key)+2)
        sub(/[[:space:]]+#.*/, "", value)
        sub(/^["'\''"]/, "", value)
        sub(/["'\''"]$/, "", value)
        print value
        exit
      }
    }' "$ENV_FILE"
}

INGRESS_TOKEN="$(env_value EDUCATION_XROAD_INGRESS_TOKEN)"
TOKEN_PIN="$(env_value XROAD_TOKEN_PIN)"
API_KEYS="$(env_value EDUCATION_API_KEYS)"

[[ ${#INGRESS_TOKEN} -ge 32 ]] || fail "EDUCATION_XROAD_INGRESS_TOKEN must be set and at least 32 characters."
[[ "$INGRESS_TOKEN" != *' '* ]] || fail "Ingress token must not contain whitespace."
[[ -n "$TOKEN_PIN" ]] || fail "Set a unique XROAD_TOKEN_PIN in .env."
[[ "$TOKEN_PIN" != "123456xrd!" ]] || fail "Refusing the demonstration XROAD_TOKEN_PIN."
[[ ${#TOKEN_PIN} -ge 12 ]] || fail "XROAD_TOKEN_PIN must be at least 12 characters."
[[ -n "$API_KEYS" ]] || fail "EDUCATION_API_KEYS must be set in .env."

CERT="$SECRET_DIR/education-provider.crt"
KEY="$SECRET_DIR/education-provider.key"
CLIENT_CA="$SECRET_DIR/security-server-client-ca.pem"
for file in "$CERT" "$KEY" "$CLIENT_CA"; do
  [[ -s "$file" ]] || fail "Missing or empty required file: $file"
done

# Refuse a broadly readable private key. Group/other permission bits must be zero.
if find "$KEY" -perm /077 -print -quit | grep -q .; then
  fail "Ingress private key permissions are too broad; use chmod 600."
fi

openssl x509 -in "$CERT" -noout >/dev/null 2>&1 || fail "Ingress certificate is not a readable PEM X.509 certificate."
openssl pkey -in "$KEY" -noout >/dev/null 2>&1 || fail "Ingress private key is invalid or encrypted/unreadable."
openssl x509 -in "$CLIENT_CA" -noout >/dev/null 2>&1 || fail "Client CA file must contain a PEM X.509 certificate."

openssl x509 -in "$CERT" -checkend 0 -noout >/dev/null 2>&1 || fail "Ingress certificate is expired or not yet valid."
openssl x509 -in "$CLIENT_CA" -checkend 0 -noout >/dev/null 2>&1 || fail "Client CA certificate is expired or not yet valid."

CERT_PUB="$(openssl x509 -in "$CERT" -pubkey -noout | openssl pkey -pubin -outform DER 2>/dev/null | openssl dgst -sha256)"
KEY_PUB="$(openssl pkey -in "$KEY" -pubout -outform DER 2>/dev/null | openssl dgst -sha256)"
[[ "$CERT_PUB" == "$KEY_PUB" ]] || fail "Ingress certificate and private key do not match."

SAN="$(openssl x509 -in "$CERT" -noout -ext subjectAltName 2>/dev/null || true)"
grep -Fq "DNS:education-xroad-ingress" <<<"$SAN" || fail "Ingress certificate SAN must include DNS:education-xroad-ingress for the current Compose service URL."

# Validate Compose interpolation and model without printing the rendered config
# (which may contain environment secrets).
docker compose --profile xroad-education-ingress config -q || fail "Docker Compose configuration validation failed."

note "Required environment values are present."
note "Ingress certificate/key match and certificates are currently time-valid."
note "Ingress certificate SAN includes education-xroad-ingress."
note "Compose model validates for the education ingress profile."
printf '\nPreflight passed. This is not an X-Road registration, mTLS handshake, ACL, or end-to-end acceptance test.\n'
