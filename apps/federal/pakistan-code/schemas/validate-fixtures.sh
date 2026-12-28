#!/usr/bin/env sh
set -eu
SCHEMA="apps/federal/pakistan-code/schemas/pakistan-profile.xsd"
FIXTURES="apps/federal/pakistan-code/schemas/fixtures"
for fixture in \
  "$FIXTURES/federal-synthetic.xml" \
  "$FIXTURES/ict-synthetic.xml" \
  "$FIXTURES/punjab-synthetic.xml" \
  "$FIXTURES/sindh-synthetic.xml" \
  "$FIXTURES/khyber-pakhtunkhwa-synthetic.xml" \
  "$FIXTURES/balochistan-synthetic.xml" \
  "$FIXTURES/gilgit-baltistan-synthetic.xml" \
  "$FIXTURES/azad-jammu-and-kashmir-synthetic.xml"; do
  xmllint --noout --schema "$SCHEMA" "$fixture"
done
if xmllint --noout --schema "$SCHEMA" "$FIXTURES/invalid-unknown-jurisdiction.xml" >/dev/null 2>&1; then
  echo "Negative fixture unexpectedly passed schema validation" >&2
  exit 1
fi
echo "Pakistan profile XML fixtures passed (8 valid jurisdictions, 1 rejected)."
