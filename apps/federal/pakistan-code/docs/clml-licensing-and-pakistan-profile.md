# CLML reuse and Pakistan legislative data profile

## 1. Licensing decision

**Reuse is permitted with conditions.** The official legislation.gov.uk reuse documentation states that all content on legislation.gov.uk and its GitHub page is available under the Open Government Licence v3.0. OGL v3.0 permits copying, distribution, adaptation and commercial or non-commercial reuse. It requires an attribution statement acknowledging copyright, source and licence, with a link to the licence where possible.

Required attribution for any CLML material copied or adapted into this project:

> © Crown copyright. Reproduced or adapted from the Crown Legislation Markup Language (CLML) schema maintained by The National Archives / legislation.gov.uk, under the Open Government Licence v3.0. Changes have been made for the Pakistan Code data profile. This project is independent and is not endorsed by The National Archives or the UK Government.

Links:
- Schema source: https://github.com/legislation/clml-schema
- Schema guide: https://legislation.github.io/clml-schema/userguide.html
- Reuse terms: https://legislation.github.io/data-documentation/reuse-licence.html
- OGL v3.0: https://www.nationalarchives.gov.uk/doc/open-government-licence/version/3/

The schema repository identifies the material as Crown copyright 2018–2023 and documents CLML schema version 2.6 (released 2 June 2023). The repository's GitHub licence metadata is not populated; the authoritative reuse statement is therefore recorded here as the basis for reuse. Before copying the complete schema distribution into this repository, pin the upstream commit/release, preserve upstream file headers and notices, include the complete OGL text or stable link, and review the complete distribution for third-party items and separate terms. Do not copy UK legislation content as if it were Pakistani law.

Some legislation.gov.uk content is dual-licensed (including certain EUR-Lex-derived content); third-party material, logos, trademarks and other excluded rights require separate review. The CLML schema's OGL permission does not confer rights over Pakistani government publications.

## 2. How CLML should be used

CLML is expressly designed to describe UK primary and secondary legislation and EU-origin legislation. Its structural features are useful: document metadata, hierarchical provisions, schedules, tables, formulas, footnotes, cross-references, explanatory material, amendment effects and publication/version relationships.

Do not treat CLML's UK-specific document classes, authority codes, territorial extents, commencement conventions or editorial assumptions as Pakistan's legal ontology. Use a Pakistan profile and explicit mappings. Keep upstream namespaces and schema files unmodified where possible; place Pakistan-specific metadata in a separately versioned extension namespace or companion manifest. Never silently redefine upstream elements.

## 3. Pakistan profile — minimum metadata

Every published instrument should have:

- Stable platform identifier and canonical URI.
- Jurisdiction: federal, Islamabad Capital Territory, Punjab, Sindh, Khyber Pakhtunkhwa, Balochistan, or another formally recognised territory/authority where applicable.
- Instrument class: Constitution, Act, Ordinance, rules, regulations, order, notification, by-law, or other verified category.
- Official title, short title, language, and parallel-language relationships.
- Enacting/making authority and responsible ministry/department/assembly.
- Gazette name, part/section, issue number, publication date and page/reference.
- Bill/assent/making dates where applicable and evidenced.
- Commencement date and provision-level commencement where applicable.
- Territorial application/extent and any exclusions.
- Original/enacted manifestation and every later official amendment/correction.
- Consolidation status, editorial responsibility, “law as at” date and verification status.
- Repeal, expiry, sunset, suspension or prospective provisions only where verified.
- Source URI, source file checksum, retrieval timestamp, ingestion actor/process, and provenance record.

A document's lifecycle status must not be inferred from its latest publication date. “Current”, “in force”, “repealed” and “prospective” require authoritative evidence and legal review. Preserve unknown values as unknown.

## 4. Document model and versioning

Model separately:
1. **Instrument identity** — the enduring legal work.
2. **Manifestation** — an official Gazette scan, official HTML/XML or other source representation.
3. **Expression/version** — as enacted, amended to a stated date, or a historical point-in-time text.
4. **Provision** — article/section/rule/regulation/subsection/paragraph/schedule part with stable local identifier.
5. **Amendment event** — amending instrument, target provision, operation (insert, substitute, repeal, omit, renumber), effective date, and verification evidence.
6. **Editorial consolidation** — a derived view, explicitly labelled, with source versions and amendment events used to produce it.

Never overwrite an enacted source. Store original bytes immutably, checksum them, and retain the transformation/version chain. If the effect of an amendment cannot be established, publish the source instrument and mark the consolidated effect unresolved rather than guessing.

## 5. Language and accessibility

Store each language manifestation independently and link translations/parallel texts to the same instrument only after human verification. Support Urdu right-to-left layout, Unicode text, script-aware search normalisation and accessible bilingual navigation. Do not machine-translate legal text and present it as authoritative. A language label is a property of a manifestation, not an assumption that every provision has an official translation.

## 6. Publication workflow and governance

A production editorial workflow should require:
- Source authority allow-list and provenance capture.
- Malware scanning and safe document parsing.
- Human legal/editorial review of metadata and structure.
- Two-person approval for publication and correction.
- Immutable source and publication snapshots.
- Amendment-effect review and reproducible consolidation.
- Tamper-evident audit trail with independent retention.
- Public correction history and clear legal-status disclaimers.
- Role separation between source ingestion, editing, legal review and publication.
- Backups, disaster recovery, accessibility testing and security assessment.

This repository currently implements none of these production controls. The browser catalogue is a non-operational synthetic prototype.

## 7. Next technical step

Before enabling live ingestion, obtain written approval from the relevant Pakistani publication authorities for each source and reuse terms. Then pin CLML 2.6 and build an independently versioned Pakistan profile with conformance fixtures for federal and each provincial instrument class. Validate sample documents from official sources only after rights and legal review.
