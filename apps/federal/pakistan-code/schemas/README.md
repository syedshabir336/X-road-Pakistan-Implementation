# Schema dependencies and Pakistan profile

## CLML upstream dependency record

The intended upstream starting point is Crown Legislation Markup Language (CLML) schema **2.6**.

- Repository: https://github.com/legislation/clml-schema
- Reviewed upstream commit: `d267926900f40843dd75e165f47e6172c55d0a40`
- Top-level schema: `schema/legislation.xsd`
- Upstream namespace: `http://www.legislation.gov.uk/namespaces/legislation`
- Release date: 2023-06-02
- Reuse basis: Open Government Licence v3.0, as stated by the official legislation.gov.uk reuse documentation.

**CLML is not vendored in this change.** The full distribution is modular and references off-the-shelf standards as well as CLML modules. Do not represent the Pakistan profile checks below as CLML document validation. Before vendoring, inventory every schema/include/import and accompanying notice at the pinned commit, then separately review third-party modules and their terms. Preserve upstream files unmodified and retain the OGL attribution in the licensing/profile document.

## Pakistan companion metadata profile

- `pakistan-profile.xsd` defines the versioned `urn:pakistan-code:profile:1.0` metadata namespace.
- It captures Pakistan jurisdiction, instrument class, issuing authority, Gazette citation, assent/making and commencement dates, territorial extent, language-specific manifestations, source URI, optional SHA-256, retrieval time, and explicitly reviewed lifecycle status.
- It is a companion metadata contract. It does not redefine CLML elements, assert legal validity, or provide a Pakistan legal ontology.
- The enumerated jurisdictions and instrument classes are controlled platform values; production onboarding requires legal/authority review and versioned governance.

## Offline conformance fixtures

Run from the repository root:

```sh
sh apps/federal/pakistan-code/schemas/validate-fixtures.sh
```

The script uses `xmllint` and the local XSD only. Three clearly fictional positive fixtures cover federal, Sindh and Balochistan profile records; a negative fixture confirms that an unknown jurisdiction is rejected. The fixtures contain no actual law, Gazette citation, official URL or government-sourced metadata.

**Important validation boundary:** this validates only the Pakistan companion metadata profile. It does not validate CLML legislation XML. Complete CLML vendoring, offline CLML schema compilation, and representative federal/provincial CLML document fixtures remain a separate milestone after the complete upstream dependency and licensing inventory has been verified.

See `../docs/clml-licensing-and-pakistan-profile.md` for attribution, source-rights and legal-status safeguards.
