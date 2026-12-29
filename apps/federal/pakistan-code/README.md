# Pakistan Code — legislative information platform

A citizen-facing legislative information and discovery platform, inspired by the usability and structured-publication approach of legislation.gov.uk. This is an independent, non-governmental proof of concept; it is not an official source of Pakistani law and is not connected to Parliament, the Gazette of Pakistan, provincial assemblies, or government legal databases.

## Current scope

- Accessible, responsive catalogue prototype with keyword search and filters for jurisdiction, instrument type, year and lifecycle status.
- Federal and provincial jurisdiction model, with room for territorial/Islamabad Capital Territory instruments and source-authority metadata.
- Data-model and XML interchange design based on the reusable structural concepts in Crown Legislation Markup Language (CLML).
- A versioned Pakistan companion metadata XSD in `schemas/pakistan-profile.xsd`, with offline positive and negative XML conformance fixtures.
- A Pakistan CLML package-manifest XSD in `schemas/clml-package-manifest.xsd`, linking a CLML 2.6 document URI to the Pakistan metadata sidecar without modifying the upstream CLML grammar.
- Optional Pakistan profile structures for commencement mechanisms, amendment events and explicit provision-level CLML `eId` mappings, each carrying verification/review state.
- A portal format-status panel distinguishing available Pakistan metadata, CLML package staging, and full CLML validation (not yet available).
- A source-linked Pakistan Penal Code, 1860 catalogue entry and companion metadata record at `data/pakistan-penal-code-1860.xml`. The record links to the Ministry of Law and Justice's English PDF and preserves its "Under Review" status.
- PPC Chapter I sections 1–5 transcribed as the first explicitly unreviewed structured batch at `data/ppc-batches/chapter-01-sections-001-005.xml`, validated against a separate staging schema.
- Clear provenance, version, commencement, amendment and legal-status fields in the proposed data contract.
- English and Urdu presentation fields; language availability is recorded per manifestation rather than assumed.
- Explicit separation between enacted text, editorial consolidation, amendment events and non-authoritative editorial annotations.

Other sample catalogue entries and all jurisdiction XML fixtures remain fictional; only the Pakistan Penal Code source-linked metadata and the explicitly unreviewed PPC staging batches are presented as source-derived.

The portal remains a proof-of-concept catalogue. It has no API, database, automated document ingestion, amendment engine, official source feed, authentication or publication workflow. The Pakistan Penal Code entry is **metadata plus a link to the official source**, accompanied by limited staging batches; it is not a complete conversion of the Act into CLML. The companion XSD validates Pakistan profile metadata, lifecycle/amendment metadata and the declared CLML crosswalk only; the CLML package-manifest XSD validates sidecar linkage only; the separate legislation staging XSD validates interim PPC batches. None currently validates a CLML legislation document. Do not rely on this prototype for legal advice or compliance.

## Pakistan Penal Code source record

- Official catalogue: https://pakistancode.gov.pk/english/UY2FqaJw1-apaUY2Fqa-apaUY2Npa5lo-sg-jjjjjjjjjjjjj
- Official English PDF: https://pakistancode.gov.pk/pdffiles/administratord5622ea3f15bfa00b17d2cf7770a8434.pdf
- Instrument: Pakistan Penal Code, 1860, Act No. XLV of 1860.
- Promulgation date shown by the Ministry's catalogue: 6 October 1860.
- Source status: **Under Review**. The Ministry's disclaimer says its website content is for information purposes and directs users to relevant Gazette notifications where there is doubt.
- The metadata XML deliberately records lifecycle status as `unverified` and `verified="false"`. No current-in-force assertion, Gazette citation, amendment completeness claim, commencement verification or source-file checksum is made.
- The source PDF is linked, not copied into this repository. The official copy used for cross-reference in this project is labelled last amended 16 February 2017; a searchable secondary transcription says it reflects a 2025 amendment but also warns that its provision-by-provision review is ongoing. These are distinct source versions and must not be conflated.
- Batch 1 covers only Chapter I, sections 1–5. Its transcription is machine-assisted from the searchable secondary page and remains unreviewed. Source-note anchors and explicit omitted subparagraphs/illustrations are retained; footnote contents and Gazette amendment verification remain outstanding.

## Legal and data-source safeguards

- The upstream CLML schema is reusable under the Open Government Licence v3.0 (OGL v3.0), according to the official legislation.gov.uk reuse statement. Any redistributed CLML schema files or adaptations must retain Crown copyright/source attribution, link to OGL v3.0, and identify changes.
- CLML was designed for UK legislation. It is used here as an interoperability/structural foundation only; it is not treated as a complete Pakistan legal ontology. Pakistan-specific jurisdiction, issuing authority, gazette citation, assent, commencement, territorial extent, language, amendment and legal-status semantics must be modelled explicitly.
- CLML 2.6 is pinned in `schemas/README.md`, but the complete upstream schema distribution is **not yet vendored**. Its modular include/import graph and all third-party components must be inventoried and licence-reviewed before copying. The current CI validates the Pakistan metadata profile (including a synthetic Pakistan-to-CLML mapping), a synthetic CLML package manifest, and the project's interim PPC staging format. It does not yet validate CLML legislation documents.
- Required attribution for copied or adapted CLML material is recorded in `docs/clml-licensing-and-pakistan-profile.md`. Do not copy UK legislation content as if it were Pakistani law.
- Pakistan legislative texts and Gazette reproductions must be sourced from the relevant official authority and reviewed for applicable Pakistani copyright, publication and reuse terms. The UK OGL does not license Pakistani source material.
- Never present a generated or consolidated text as authoritative. Each text must retain its source, publication citation, source file checksum, ingest timestamp, version basis, and review status.

## Validate the Pakistan metadata profile and PPC staging batch

From the repository root, install `xmllint` (provided by the `libxml2-utils` package on Ubuntu/Debian) and run:

```sh
sh apps/federal/pakistan-code/schemas/validate-fixtures.sh
xmllint --noout apps/federal/pakistan-code/schemas/legislation-staging.xsd
xmllint --noout --schema apps/federal/pakistan-code/schemas/legislation-staging.xsd \
  apps/federal/pakistan-code/data/ppc-batches/chapter-01-sections-001-005.xml
```

The fixture set includes fictional records for all eight configured jurisdictions, the Pakistan Penal Code metadata record, and one deliberately invalid jurisdiction. The PPC batch check validates only the interim chapter/section staging format, not CLML XML.

## Suggested local preview

Open `portal/index.html` directly in a browser. The Pakistan Penal Code entry links to the Ministry's official PDF; other catalogue examples remain labelled as fictional demonstration data.

## Planned service boundary

A future API should provide read-only public catalogue and document endpoints first. Editorial ingestion and amendment processing should be a separate, tightly controlled workflow with immutable source artefacts, dual review, signed publication approval, version history and independent audit retention. No law should be marked current or in force without an authoritative source and verified legal review.

## Licensing

Project code and project-authored material remain subject to the repository's top-level licence. Upstream CLML material, when vendored, remains under its upstream terms and must carry the attribution described in `docs/clml-licensing-and-pakistan-profile.md`.

## Pakistan Penal Code source ingestion staging

The official Ministry PDF currently linked in the catalogue is 179 pages and carries a printed document date of 30 November 2025. The source listing labels the instrument **Under Review**. These details are recorded in `data/pakistan-penal-code-source-manifest.json`; the printed date is not treated as proof that the text is a complete or current consolidation. Source reuse rights review remains pending, so the PDF and extracted full text are not committed to this repository.

A page-preserving extraction utility is provided for a locally obtained, rights-cleared copy of the PDF:

```sh
python apps/federal/pakistan-code/tools/extract_ppc_source.py /path/to/pakistan-penal-code.pdf \
  --output /path/to/ppc-source-extraction.xml
xmllint --noout --schema apps/federal/pakistan-code/schemas/source-extraction.xsd \
  /path/to/ppc-source-extraction.xml
```

This creates a staging XML document in `urn:pakistan-code:source-extraction:0.1`, preserving page and line order. It is deliberately **not CLML**, not the Pakistan metadata profile, and not a semantic conversion into chapters/sections. Each output is marked machine-extracted and unreviewed. The source PDF must be retained and compared page-by-page; footnotes, amendment notes, omissions, repeals, tables and OCR/layout errors need editorial verification before a legislative XML conversion can be accepted.

All PPC batches use a separate interim schema in `schemas/legislation-staging.xsd` and is likewise **not CLML**. Each batch follows the same narrow, source-cited, unreviewed convention, with independent collation against the official PDF and Gazette materials before any legal publication.

The complete text conversion remains pending. The repository does not yet contain a rights-cleared CLML dependency closure, offline upstream CLML validation, a Pakistan-specific full-text CLML mapping, or a verified consolidated PPC text. The package manifest and proposed provision crosswalk are not substitutes for those components. Do not publish staging batches as law.

## PPC Chapter II transcription batches

Two additional limited batches are now staged:

- `data/ppc-batches/chapter-02-sections-006-021.xml` — sections 6–21, including explicit omitted/repealed section states.
- `data/ppc-batches/chapter-02-sections-022-052A.xml` — sections 22–52A.

Both carry official-PDF and secondary-transcription provenance and are marked machine-transcribed and unreviewed. Batch 3 section 37 currently summarizes its illustrations rather than reproducing them verbatim; that is an explicit known incompleteness, not accepted final text. Footnote apparatus and amendment histories also remain to be collated. CI validates XML structure only; schema validity does not establish textual accuracy or legal currency.


## PPC Chapter III transcription batch

- `data/ppc-batches/chapter-03-sections-053-075.xml` — Chapter III, sections 53–75, including explicit omitted/repealed states for sections 56, 58–59 and 61–62, and the omitted clause in section 75.
- This batch is machine-transcribed from the searchable secondary edition and remains unreviewed. The wording/illustrations in sections 69 and 71 are explicitly condensed or normalized and must be replaced by verbatim, source-checked text. Footnote apparatus and Gazette amendment history remain outstanding.
- The staging schema allows an explicit status on section records so omitted/repealed provisions can be represented without inventing operative text. This schema change does not make the text legally verified.


## PPC Chapter IV transcription batch

- `data/ppc-batches/chapter-04-sections-076-106.xml` — Chapter IV, General Exceptions, sections 76–106.
- The batch carries the official Ministry PDF and searchable secondary transcription as separate provenance sources. The working text was compared against the official PDF's Chapter IV pages (PDF pages 44–52); it remains machine-transcribed and unreviewed, not a verified consolidation or statement of current law.
- The batch retains the available illustrations (including both illustrations in section 76 and the full lettered illustrations in sections 81, 92 and 98), explanations, provisos and enumerated subparagraphs. It records no omitted or repealed numbered section within sections 76–106 because none is marked as such in the consulted editions.
- The official PDF's Chapter IV page range contains one explicit superscript source-note marker: marker 1 on sections 82–83, with the note "Subs. by Act X (Second Amdt.) of 2016, s. 2 and 3." The marker is now linked to both sections and the note is represented as a structured `sourceNote` node. This records the source's editorial note; it does not independently verify the amending Act, Gazette publication, commencement, or territorial application.
- The staging XSD now supports labelled `proviso` elements and optional structured source notes linked from sections. CI validates the Chapter IV XML against that interim schema; this validates structure only, not textual accuracy or legal status. The Ministry marks the source **Under Review**, and amendment completeness remains unestablished pending Gazette collation.

Validate the Chapter IV batch from the repository root with:

```sh
xmllint --noout --schema apps/federal/pakistan-code/schemas/legislation-staging.xsd \
  apps/federal/pakistan-code/data/ppc-batches/chapter-04-sections-076-106.xml
```

## PPC Chapter V transcription batch

- `data/ppc-batches/chapter-05-sections-107-120.xml` — Chapter V, Of Abetment, sections 107–120, including section 108A.
- The batch is transcribed from the searchable secondary edition and compared with the official Ministry PDF's Chapter V pages (PDF pages 52–59). It remains machine-transcribed and unreviewed; this comparison is not legal verification or proof of current law.
- Explanations, provisos, illustrations and conditional subparagraphs are represented as separate staging nodes. The source's amendment notes for section 108A, section 109 and the Law Reforms Ordinance, 1972 substitution in sections 115, 118 and 119 are encoded as structured source notes linked to the relevant sections.
- The Ministry marks the official source **Under Review**. Gazette copies, amendment completeness, commencement and territorial applicability remain to be independently verified. XML schema validation establishes structure only.

Validate the Chapter V batch from the repository root with:

```sh
xmllint --noout --schema apps/federal/pakistan-code/schemas/legislation-staging.xsd \
  apps/federal/pakistan-code/data/ppc-batches/chapter-05-sections-107-120.xml
```


## PPC Chapter VI transcription batch

- `data/ppc-batches/chapter-06-sections-121-130.xml` stages Chapter VI, sections 121–130, including inserted sections 121A, 123A, 123B and 124A.
- The working transcription is based on the official Ministry PDF pages 59–62. Amendment/source notes visible in the official PDF are represented as structured `sourceNote` entries linked to affected sections.
- This batch is machine-transcribed and unreviewed. **It contains explicit editorial placeholders and non-verbatim passages**, notably the historical office-holder wording in section 124 and the layout/labels around section 121 illustrations. These must be replaced by verbatim source-collated text before legal use. Bracketed text is transcription notation, not a claim that brackets are part of the operative statutory wording.
- The Ministry source is marked **Under Review**. Gazette copies, amendment completeness, commencement and territorial application have not been independently verified. CI checks XML structure only.
- The batch deliberately makes no statement about current enforceability or legal effect of any provision.

Validate locally:

```sh
xmllint --noout --schema apps/federal/pakistan-code/schemas/legislation-staging.xsd \\
  apps/federal/pakistan-code/data/ppc-batches/chapter-06-sections-121-130.xml
```


## PPC Chapters V–VII staging batches

The following additional batches are available under `data/ppc-batches/`:

- `chapter-05-sections-107-120.xml` — Chapter V, including section 108A and structured explanation/proviso/illustration content.
- `chapter-06-sections-121-130.xml` — Chapter VI, with amendment/source-note references and explicit editorial caveats for section 124 and section 121 illustration layout.
- `chapter-07-sections-131-140.xml` — Chapter VII, including section 138A retained as repealed, the explanation to section 131 and the exception in section 136.
- `chapter-08-sections-141-160.xml` — Chapter VIII, including structured common-object subparagraphs in section 141, the explanations to sections 141 and 151, and source-note references for adapted/amended text.
- `chapter-09-sections-161-171.xml` — Chapter IX, including the definition and illustrations under section 161, inserted sections 165A–165B, and the renumbered two-part section 166.

All three remain `machine-transcribed-unreviewed`. The Chapter VII staging schema now represents exception and repeal nodes explicitly. The source-note apparatus for sections 139–140 still requires Gazette-level collation; the Chapter VI section 124 text and section 121 illustration layout require verbatim source correction. XML schema validity is structural only and does not establish textual accuracy, amendment completeness, commencement or current legal effect.


## PPC Chapter IXA transcription batch

- `data/ppc-batches/chapter-09a-sections-171A-171J.xml` stages Chapter IXA, “Of Offences Relating to Elections”, sections 171A–171J, including the candidate/electoral-right definitions, bribery, undue influence, personation, election-related statements/payments/accounts and section 171J.
- The working transcription is cross-read against the official Ministry PDF pages 72–74 and carries separate official-source and searchable-secondary-transcription provenance. It remains machine-transcribed and unreviewed; bracketed amendment text and historical monetary amounts are source transcription, not a verified current penalty schedule.
- Source notes are linked for the printed amendment note to section 171H and insertion note for section 171J. Exact footnote marker placement, brackets and punctuation require visual page-image collation and Gazette-level review. The Ministry lists the source as **Under Review**.
- CI validates the interim staging XML structure only. It does not establish textual accuracy, amendment completeness, commencement, territorial application or current legal effect.


## PPC Chapter X transcription batches

- `data/ppc-batches/chapter-10-sections-172-175.xml` begins Chapter X, “Of Contempts of the Lawful Authority of Public Servants”, with sections 172–175, including the section 174 illustrations and amendment/source-note annotations.
- This is a partial chapter batch, not the complete Chapter X. It is cross-read against official Ministry PDF pages 74–75 and carries official-source plus secondary-transcription provenance. All text remains machine-transcribed and unreviewed; amendment brackets and historic amounts must not be treated as a verified current penalty schedule.
- CI validates the interim staging XML structure only. It does not establish transcription accuracy, amendment completeness, commencement, territorial application or current legal effect.


## PPC Chapter X sections 176–180 transcription batch

- `data/ppc-batches/chapter-10-sections-176-180.xml` stages sections 176–180, including both illustrations and the shared explanation under section 177, plus amendment/source-note references.
- The working transcription is cross-read against official Ministry PDF pages 76–77 and the searchable secondary transcription. It remains machine-transcribed and unreviewed; the Ministry source is marked **Under Review**.
- A discrepancy was identified in section 176: the official PDF shows the bracketed amount in its final paragraph as **three thousand rupees**, while the consulted searchable secondary transcription displays **one thousand rupees**. The staging batch follows the official PDF reading and explicitly flags the discrepancy for visual page-image and Gazette review; neither rendering is treated as a verified current penalty.
- The section 177 explanation retains the historical territorial wording as printed, with the source-note trail recorded separately. Section 178's inserted affirmation wording and the monetary amendment notes for sections 176–180 are also represented.
- CI validates this batch against the interim staging XSD. This establishes XML structure only, not textual accuracy, amendment completeness, commencement, territorial application or current legal effect.


## PPC Chapter X sections 181–185 transcription batch

- `data/ppc-batches/chapter-10-sections-181-185.xml` stages sections 181–185, including section 182's lettered clauses and all three illustrations, plus the visible amendment/source-note apparatus.
- The working transcription is cross-read against the official Ministry PDF pages 77–78 and searchable secondary material. It remains machine-transcribed and unreviewed; the Ministry listing marks the source **Under Review**.
- Section 182's substituted punishment formula is marked in the official PDF as substituted by Act No. IV of 2017, section 2. The PDF text extraction has irregular wording/spacing in that formula; the batch preserves the extracted wording with normalized line breaks and flags it for visual page-image and Gazette collation rather than silently treating an editorial repair as authoritative.
- The Oaths Act, 1873 insertion note for section 181 and the printed 2002 monetary substitution notes for sections 182–185 are represented as structured source notes. Bracketed amounts remain historical source notation, not a verified current penalty schedule.
- CI validates this batch against the interim staging XSD. This establishes XML structure only, not textual accuracy, amendment completeness, commencement, territorial application or current legal effect.


## PPC Chapter X sections 186–190 transcription batch

- `data/ppc-batches/chapter-10-sections-186-190.xml` stages sections 186–190, including both subsections of section 186, the two punishment clauses in section 187, and section 188's explanation and illustration.
- The working transcription is cross-read against the official Ministry PDF and searchable secondary material. It remains machine-transcribed and unreviewed; the Ministry listing marks the source **Under Review**.
- Section 186's 2016 amendment structure (Act XLIV of 2016, section 4) and the printed 2002 monetary substitution notes for sections 186–188 are recorded as structured source notes. Gazette collation and visual page-image review remain outstanding.
- Bracketed monetary amounts are retained as source transcription notation, not a verified current penalty schedule. Sections 189–190 have no monetary source-note marker in the consulted extract.
- CI validates this batch against the interim staging XSD. This establishes XML structure only, not textual accuracy, amendment completeness, commencement, territorial application or current legal effect.


## PPC Chapter XI sections 191–195 transcription batch

- `data/ppc-batches/chapter-11-sections-191-195.xml` stages sections 191–195, including section 191's two explanations and five illustrations, section 192's three illustrations, section 193's three explanations and surviving illustration, and the relevant illustration and alternative consequence in sections 194–195.
- The working text is cross-read against the official Ministry PDF pages 80–81 and searchable secondary material. The Ministry lists the PPC as **Under Review**; this batch remains machine-transcribed and unreviewed.
- Section 193's omitted historical illustration is not recreated. The omission and the historical wording deletion in Explanation 1 are recorded in structured source notes.
- Historical amendment notes for sections 194–195 (including the Law Reforms Ordinance, 1972 substitutions) are recorded from the official PDF footnote apparatus. These notes are not a substitute for Gazette-level collation or a current-law determination.
- CI validates this batch against the interim staging XSD. This establishes XML structure only, not textual accuracy, amendment completeness, commencement, territorial application or current legal effect.


## PPC Chapter XI sections 196–200 transcription batch

- `data/ppc-batches/chapter-11-sections-196-200.xml` stages sections 196–200, covering use of known false evidence, false certificates, false declarations and use of such declarations.
- The working text is cross-read against the official Ministry PDF page 82 and a separately searchable Pakistan Code PDF transcription. Section 200's explanation concerning declarations inadmissible for informality is retained.
- This batch is machine-transcribed and unreviewed. Visual page-image review, Gazette-level collation, amendment completeness, commencement and territorial application remain outstanding; the Ministry lists the PPC as **Under Review**.
- CI validates the XML against the interim staging XSD. This establishes structure only, not textual accuracy or current legal effect.


## PPC Chapter XI sections 201–205 transcription batch

- `data/ppc-batches/chapter-11-sections-201-205.xml` stages sections 201–205, covering disappearance of evidence, failures to report offences, false offence information, destruction of evidence documents and false personation in proceedings.
- Section 201's three punishment bands and illustration are retained. Section 203's explanation and historical amendment notes are recorded from the official PDF.
- This batch is machine-transcribed and unreviewed. Visual page-image review, Gazette-level collation, amendment completeness, commencement and territorial application remain outstanding; the Ministry lists the PPC as **Under Review**.
- CI validates the XML against the interim staging XSD. This establishes structure only, not textual accuracy or current legal effect.
