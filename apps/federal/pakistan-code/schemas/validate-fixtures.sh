#!/usr/bin/env sh
set -eu
SCHEMA="apps/federal/pakistan-code/schemas/pakistan-profile.xsd"
FIXTURES="apps/federal/pakistan-code/schemas/fixtures"
for fixture in "$FIXTURES"/federal-synthetic.xml "$FIXTURES"/sindh-synthetic.xml "$FIXTURES"/balochistan-synthetic.xml; do
  xmllint --noout --schema "$SCHEMA" "$fixture"
done
if xmllint --noout --schema "$SCHEMA" "$FIXTURES/invalid-unknown-jurisdiction.xml" >/dev/null 2>&1; then
  echo "Negative fixture unexpectedly passed schema validation" >&2
  exit 1
fi
echo "Pakistan profile XML fixtures passed (3 valid, 1 rejected)."
