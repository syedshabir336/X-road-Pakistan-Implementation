#!/usr/bin/env sh
set -eu
SCHEMA="apps/federal/pakistan-code/schemas/pakistan-profile.xsd"
CLML_PACKAGE_SCHEMA="apps/federal/pakistan-code/schemas/clml-package-manifest.xsd"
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
xmllint --noout --schema "$SCHEMA" apps/federal/pakistan-code/data/pakistan-penal-code-1860.xml
if xmllint --noout --schema "$SCHEMA" "$FIXTURES/invalid-unknown-jurisdiction.xml" >/dev/null 2>&1; then
  echo "Negative fixture unexpectedly passed schema validation" >&2
  exit 1
fi
xmllint --noout --schema "$SCHEMA" "$FIXTURES/clml-pakistan-mapping-synthetic.xml"
xmllint --noout --schema "$CLML_PACKAGE_SCHEMA" "$FIXTURES/clml-package-synthetic.xml"
echo "Pakistan profile and CLML package manifest validation passed (8 synthetic jurisdictions, 1 PPC metadata record, 1 rejected negative fixture, 1 synthetic Pakistan CLML mapping, 1 synthetic CLML package)."
