#!/usr/bin/env bash
# Live X-Road acceptance check: one approved consumer must succeed and one
# registered-but-unapproved consumer must be denied by the provider Security Server.
set -euo pipefail

: "${XROAD_APPROVED_OFFICE_URL:?Set to the SS2 client-proxy URL for the office-directory GET operation}"
: "${XROAD_APPROVED_CLIENT_ID:?Set to the registered approved consumer subsystem ID}"
: "${XROAD_DENIED_OFFICE_URL:?Set to the SS3 client-proxy URL for the same operation}"
: "${XROAD_DENIED_CLIENT_ID:?Set to the registered but unapproved consumer subsystem ID}"

tmpdir="$(mktemp -d)"
trap 'rm -rf "$tmpdir"' EXIT

request_status() {
  local url="$1"
  local client_id="$2"
  local output="$3"
  curl --silent --show-error --connect-timeout 5 --max-time 25 \
    --output "$output" --write-out '%{http_code}' \
    --header "X-Road-Client: ${client_id}" \
    --header 'Accept: application/json' \
    "$url"
}

approved_status="$(request_status "$XROAD_APPROVED_OFFICE_URL" "$XROAD_APPROVED_CLIENT_ID" "$tmpdir/approved.json")"
if [[ ! "$approved_status" =~ ^2[0-9][0-9]$ ]]; then
  echo "FAIL: approved consumer expected a 2xx response, received HTTP ${approved_status}." >&2
  exit 1
fi

denied_status="$(request_status "$XROAD_DENIED_OFFICE_URL" "$XROAD_DENIED_CLIENT_ID" "$tmpdir/denied.json")"
if [[ "$denied_status" =~ ^2[0-9][0-9]$ ]]; then
  echo "FAIL: unapproved consumer unexpectedly received HTTP ${denied_status}." >&2
  exit 1
fi

echo "PASS: approved consumer succeeded (HTTP ${approved_status}); unapproved consumer was denied (HTTP ${denied_status})."
