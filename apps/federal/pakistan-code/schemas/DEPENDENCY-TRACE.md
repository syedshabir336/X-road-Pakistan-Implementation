# CLML 2.6 selected-schema dependency trace

- Upstream: `legislation/clml-schema`
- Immutable commit: `d267926900f40843dd75e165f47e6172c55d0a40`
- Entry point: `schema/legislation.xsd`
- Scope: source-level include/import trace for the legislation entry point; not a vendoring approval or offline compilation result.

## Edges inspected

The following edges were read from the pinned upstream files. Paths are resolved relative to the file containing each `schemaLocation`.

| Source | Local dependencies observed |
|---|---|
| `schema/legislation.xsd` | `schema/schemaLegislationCore.xsd` |
| `schema/schemaLegislationCore.xsd` | `schema/schemaLegislationIncludes.xsd`, `schema/schemaLegislationMain.xsd`, `schema/schemaLegislationExplanatoryNotes.xsd`, `schema/schemaLegislationCommon.xsd`, `schemaModules/schemaCommonNonEdit.xsd`, `schemaModules/errors.xsd`, `schema/schemaLegislationMetadata.xsd` |
| `schema/schemaLegislationIncludes.xsd` | `schema/schemaLegislationTypes.xsd`, `schemaModules/schemaDerivedTypes.xsd`, `schema/schemaLegislationCommonAttributes.xsd`, `schema/schemaLegislationAttributes.xsd`, `schema/schemaLegislationMainEU.xsd`, `schemaModules/schemaCommonElements.xsd`, `schema/schemaLegislationStructure.xsd`, `schema/schemaLegislationStructureEU.xsd`, `schema/schemaLegislationNumberedSections.xsd`, `schemaModules/schemaBasicInline.xsd`, `schema/schemaLegislationSemantics.xsd`, `schemaModules/schemaEmphasis.xsd`, `schemaModules/schemaChanges.xsd`, `schemaModules/schemaAcronymsAbbreviations.xsd`, `schemaModules/schemaFormatting.xsd`, `schemaModules/schemaCommentary.xsd`, `schemaModules/schemaFootnote.xsd`, `schemaModules/schemaMarginnote.xsd`, `schemaModules/schemaLinks.xsd`, `schema/schemaLegislationContents.xsd`, `schema/schemaLegislationContentsEU.xsd`, `schemaModules/schemaLists.xsd`, `schemaModules/schemaFormula.xsd`, `schemaModules/schemaFigure.xsd`, `schemaModules/schemaTabular.xsd`, `schemaModules/schemaVersion.xsd`, `schemaModules/schemaIncludedDocument.xsd`, `schemaModules/schemaResources.xsd`, `schema/schemaLegislationAmendments.xsd`, `schemaModules/schemaExtract.xsd`, `schema/schemaLegislationForm.xsd`, `schemaModules/schemaCitations.xsd`, `schema/schemaLegislationBoxGroup.xsd`, `schema/schemaLegislationPrelims.xsd`, `schema/schemaLegislationPrelimsEU.xsd`, `schema/schemaLegislationSignature.xsd`, `schemaModules/schemaTableTypes.xsd`, `schemaModules/schemaStrike.xsd`, `schemaModules/schemaNote.xsd` |
| `schema/schemaLegislationTypes.xsd` | `schemaModules/mathml2/mathml2.xsd`, `schemaModules/schemaTable-XHTML.xsd`, `schemaModules/errors.xsd` |
| `schema/schemaLegislationCommonAttributes.xsd` | `schemaModules/namespace.xsd` |
| `schema/schemaLegislationStructure.xsd`, `schema/schemaLegislationNumberedSections.xsd`, `schema/schemaLegislationPrelims.xsd` | `schemaModules/errors.xsd` |
| `schemaModules/schemaChanges.xsd`, `schemaModules/schemaFormula.xsd` | `schemaModules/mathml2/mathml2.xsd` |
| `schemaModules/schemaTabular.xsd`, `schema/schemaLegislationAmendments.xsd` | `schemaModules/schemaTable-XHTML.xsd` |
| `schemaModules/schemaCitations.xsd` | `schemaModules/schemaCommon.xsd` |
| `schemaModules/schemaTable-XHTML.xsd` | `schemaModules/namespace.xsd`, `schemaModules/schemaTableAttributes-FO.xsd`, `schema/legislation.xsd`, `schema/schemaLegislationTypes.xsd`, `schemaModules/schemaTableTypes.xsd` |
| `schema/schemaLegislationMetadata.xsd` | `schema/schemaLegislationMetadataEU.xsd`, `schemaModules/schemaCommon.xsd`, `schemaModules/dc.xsd`, `schemaModules/atom.xsd`, `schema/legislation.xsd`, `schemaModules/namespace.xsd`, `schemaModules/ukGovErrors.xsd` |
| `schemaModules/schemaCommonNonEdit.xsd` | `schemaModules/dc.xsd`, `schemaModules/dcterms.xsd`, `schemaModules/atom.xsd` |
| `schemaModules/dc.xsd`, `schemaModules/dcterms.xsd` | `schemaModules/namespace.xsd` |
| `schemaModules/atom.xsd` | `schemaModules/xhtml.xsd`, `schemaModules/xml.xsd` |
| `schemaModules/xhtml.xsd` | `schemaModules/local.xsd`, `schemaModules/atom.xsd`, `schemaModules/xml.xsd` |
| `schemaModules/namespace.xsd` | external W3C schema URL `http://www.w3.org/2001/03/xml.xsd` |

## Known nested MathML branch

`schemaModules/mathml2/mathml2.xsd` includes 27 sibling modules: `common/math.xsd`, `common/common-attribs.xsd`; presentation `common-types.xsd`, `common-attribs.xsd`, `characters.xsd`, `tokens.xsd`, `scripts.xsd`, `space.xsd`, `layout.xsd`, `table.xsd`, `style.xsd`, `error.xsd`, `action.xsd`; and content `common-attrib.xsd`, `tokens.xsd`, `arith.xsd`, `functions.xsd`, `logic.xsd`, `constructs.xsd`, `constants.xsd`, `elementary-functions.xsd`, `relations.xsd`, `semantics.xsd`, `sets.xsd`, `linear-algebra.xsd`, `calculus.xsd`, `vector-calculus.xsd`, `statistics.xsd`. These resolve under `schemaModules/mathml2/`.

## Limits and next actions

- This trace records inspected edges, not an automatically verified recursive closure. Remaining nested references within the MathML branch and any further imported schemas must be recursively checked before calling the closure complete.
- The XML schema reference above is external. An offline build must either vendor a rights-cleared, pinned copy with its notice or use a controlled local resolver; network resolution during CI is not acceptable.
- No file has been copied into this repository from the upstream CLML tree by this trace.
- Per-file copyright/licence notices, upstream blob identifiers, SHA-256 checksums, and redistribution decisions remain to be recorded before vendoring.
- Do not treat a schema compilation as a legal approval or as evidence that UK legal semantics are appropriate for Pakistan.
