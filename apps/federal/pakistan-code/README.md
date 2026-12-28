# Pakistan Code — legislative information platform

A citizen-facing legislative information and discovery platform, inspired by the usability and structured-publication approach of legislation.gov.uk. This is an independent, non-governmental proof of concept; it is not an official source of Pakistani law and is not connected to Parliament, the Gazette of Pakistan, provincial assemblies, or government legal databases.

## Current scope

- Accessible, responsive catalogue prototype with keyword search and filters for jurisdiction, instrument type, year and lifecycle status.
- Federal and provincial jurisdiction model, with room for territorial/Islamabad Capital Territory instruments and source-authority metadata.
- Data-model and XML interchange design based on the reusable structural concepts in Crown Legislation Markup Language (CLML).
- A versioned Pakistan companion metadata XSD in `schemas/pakistan-profile.xsd`, with offline positive and negative XML conformance fixtures.
- A source-linked Pakistan Penal Code, 1860 catalogue entry and companion metadata record at `data/pakistan-penal-code-1860.xml`. The record links to the Ministry of Law and Justice's English PDF and preserves its "Under Review" status.
- Clear provenance, version, commencement, amendment and legal-status fields in the proposed data contract.
- English and Urdu presentation fields; language availability is recorded per manifestation rather than assumed.
- Explicit separation between enacted text, editorial consolidation, amendment events and non-authoritative editorial annotations.

The portal remains a proof-of-concept catalogue. It has no API, database, automated document ingestion, amendment engine, official source feed, authentication or publication workflow. The Pakistan Penal Code entry is **metadata plus a link to the official source**, not a conversion of the complete Act into CLML or another full-text legislative schema. The companion XSD validates Pakistan profile metadata only; it does not validate CLML legislative documents. Do not rely on this prototype for legal advice or compliance.

## Pakistan Penal Code source record

- Official catalogue: https://pakistancode.gov.pk/english/UY2FqaJw1-apaUY2Fqa-apaUY2Npa5lo-sg-jjjjjjjjjjjjj
- Official English PDF: https://pakistancode.gov.pk/pdffiles/administratord5622ea3f15bfa00b17d2cf7770a8434.pdf
- Instrument: Pakistan Penal Code, 1860, Act No. XLV of 1860.
- Promulgation date shown by the Ministry's catalogue: 6 October 1860.
- Source status: **Under Review**. The Ministry's disclaimer says its website content is for information purposes and directs users to relevant Gazette notifications where there is doubt.
- The metadata XML deliberately records lifecycle status as `unverified` and `verified="false"`. No current-in-force assertion, Gazette citation, amendment completeness claim, commencement verification or source-file checksum is made.
- The source PDF is linked, not copied into this repository. The document's full text has not yet been converted into CLML or independently validated section-by-section.

## Legal and data-source safeguards

- The upstream CLML schema is reusable under the Open Government Licence v3.0 (OGL v3.0), according to the official legislation.gov.uk reuse statement. Any redistributed CLML schema files or adaptations must retain Crown copyright/source attribution, link to OGL v3.0, and identify changes.
- CLML was designed for UK legislation. It is used here as an interoperability/structural foundation only; it is not treated as a complete Pakistan legal ontology. Pakistan-specific jurisdiction, issuing authority, gazette citation, assent, commencement, territorial extent, language, amendment and legal-status semantics must be modelled explicitly.
- CLML 2.6 is pinned in `schemas/README.md`, but the complete upstream schema distribution is **not yet vendored**. Its modular include/import graph and all third-party components must be inventoried and licence-reviewed before copying. The current CI validates only the separate Pakistan metadata profile.
- Required attribution for copied or adapted CLML material is recorded in `docs/clml-licensing-and-pakistan-profile.md`. Do not copy UK legislation content as if it were Pakistani law.
- Pakistan legislative texts and Gazette reproductions must be sourced from the relevant official authority and reviewed for applicable Pakistani copyright, publication and reuse terms. The UK OGL does not license Pakistani source material.
- Never present a generated or consolidated text as authoritative. Each text must retain its source, publication citation, source file checksum, ingest timestamp, version basis, and review status.

## Validate the Pakistan metadata profile

From the repository root, install `xmllint` (provided by the `libxml2-utils` package on Ubuntu/Debian) and run:

```sh
sh apps/federal/pakistan-code/schemas/validate-fixtures.sh
```

The fixture set includes fictional records for all eight configured jurisdictions, the Pakistan Penal Code metadata record, and one deliberately invalid jurisdiction. It tests the Pakistan companion metadata XSD, not CLML XML.

## Suggested local preview

Open `portal/index.html` directly in a browser. The Pakistan Penal Code entry links to the Ministry's official PDF; other catalogue examples remain labelled as fictional demonstration data.

## Planned service boundary

A future API should provide read-only public catalogue and document endpoints first. Editorial ingestion and amendment processing should be a separate, tightly controlled workflow with immutable source artefacts, dual review, signed publication approval, version history and independent audit retention. No law should be marked current or in force without an authoritative source and verified legal review.

## Licensing

Project code and project-authored material remain subject to the repository's top-level licence. Upstream CLML material, when vendored, remains under its upstream terms and must carry the attribution described in `docs/clml-licensing-and-pakistan-profile.md`.
