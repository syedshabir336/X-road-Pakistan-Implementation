# Schema dependencies and Pakistan profile

## CLML upstream dependency record

The intended upstream starting point is Crown Legislation Markup Language (CLML) schema **2.6**.

- Repository: https://github.com/legislation/clml-schema
- Reviewed upstream commit: `d267926900f40843dd75e165f47e6172c55d0a40`
- Top-level schema: `schema/legislation.xsd`
- Upstream namespace: `http://www.legislation.gov.uk/namespaces/legislation`
- Release date: 2023-06-02
- Reuse basis: Open Government Licence v3.0, as stated by the official legislation.gov.uk reuse documentation.

**The complete CLML distribution is not vendored.** A first-pass audit of the immutable upstream tree found 105 XSD files (38 under `schema/`, 67 under `schemaModules/`) and three additional schema-adjacent files. The repository snapshot has no root LICENSE/COPYING/NOTICE file. The upstream README says the schemas describe UK legislation. The MathML schema contains a separate W3C copyright notice, and Atom, Dublin Core, XHTML and XML modules also need notice/rights review. See `UPSTREAM-INVENTORY.md` for the path manifest and vendoring gate.

Do not copy only `schema/legislation.xsd`: it includes other CLML modules and requires its full local dependency closure. Do not copy the entire upstream repository: its documentation folder contains UK legislative sample XML and other assets that are not needed for Pakistan metadata. The dependency closure and every third-party licence must be resolved before vendoring.

## Pakistan companion metadata profile

- `pakistan-profile.xsd` defines the versioned `urn:pakistan-code:profile:1.0` metadata namespace.
- It captures Pakistan jurisdiction, instrument class, issuing authority, Gazette citation, assent/making and commencement dates, territorial extent, language-specific manifestations, source URI, optional SHA-256, retrieval time, and explicitly reviewed lifecycle status.
- It is a companion metadata contract. It does not redefine CLML elements, assert legal validity, or provide a Pakistan legal ontology.
- The enumerated jurisdictions and instrument classes are controlled platform values; production onboarding requires legal/authority review and versioned governance.

## Pakistan legal lifecycle and CLML mapping profile

The Pakistan companion profile remains separate from upstream CLML and now has optional structures for:

- `Commencement`: Pakistan-specific commencement mechanism (on assent, appointed day, notification, staggered, retrospective, or unknown), verification flag, effective date, appointing authority, Gazette evidence, territorial scope and affected provisions.
- `AmendmentHistory/AmendmentEvent`: amending instrument identifier, Gazette citation, publication/effective dates, target provisions, evidence URI and an explicit operation type (insert, substitute, repeal, omit, renumber, amend, commence, suspend, revive, unknown).
- `CLMLMapping`: a versioned CLML 2.6 document URI and explicit Pakistan-provision to CLML `eId` crosswalk, each labelled proposed/reviewed/rejected and with a mapping-level verification flag.

These are optional additions to profile 1.0, so existing metadata records remain valid. They do not determine commencement or legal effect: unverified is a first-class state. The synthetic fixture uses example.invalid URIs and fictional identifiers only.

## CLML package manifest (Pakistan profile 1.0)

- The file `clml-package-manifest.xsd` defines `urn:pakistan-code:clml-package:1.0`, a Pakistan-authored sidecar manifest. It points to a CLML 2.6 document and a Pakistan metadata record; it does not wrap, modify or extend the upstream CLML document grammar.
- `CLMLDocument` records the upstream namespace and schema version, document URI and optional SHA-256. `PakistanMetadata` points to the companion `urn:pakistan-code:profile:1.0` record. Validation state is explicit.
- The synthetic fixture uses example.invalid URIs and declares `not-validated`; it is not a Pakistani instrument and does not prove that the referenced document exists.
- This manifest XSD validates package metadata only. It does **not** validate the referenced CLML XML.

## Offline conformance fixtures

Run from the repository root:

```sh
sh apps/federal/pakistan-code/schemas/validate-fixtures.sh
```

The script uses `xmllint` and the local XSDs only. It validates the Pakistan metadata fixtures, synthetic CLML package manifest and synthetic Pakistan-to-CLML mapping. Eight clearly fictional positive fixtures cover every jurisdiction currently enumerated in the Pakistan profile (federal, ICT, Punjab, Sindh, Khyber Pakhtunkhwa, Balochistan, Gilgit-Baltistan and Azad Jammu and Kashmir); a negative fixture confirms that an unknown jurisdiction is rejected. The fixtures contain no actual law, Gazette citation, official URL or government-sourced metadata.

**Validation boundary:** this validates only the Pakistan companion metadata profile. It does not validate CLML legislation XML. Complete CLML dependency and licence clearance, vendoring, offline upstream CLML schema compilation, Pakistan-specific CLML document fixtures, and semantic mapping tests remain separate milestones.

See `../docs/clml-licensing-and-pakistan-profile.md` for attribution, source-rights and legal-status safeguards.
