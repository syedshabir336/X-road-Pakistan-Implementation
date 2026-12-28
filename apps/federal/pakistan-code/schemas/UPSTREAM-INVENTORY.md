# CLML 2.6 upstream dependency inventory

## Reviewed source snapshot

- Upstream repository: https://github.com/legislation/clml-schema
- Immutable commit: `d267926900f40843dd75e165f47e6172c55d0a40`
- Upstream release: CLML 2.6, 2023-06-02
- Snapshot tree: 362 entries (347 files; 15 directories), not truncated by the Git tree API.
- Candidate schema set: 105 XSD files — 38 under `schema/` and 67 under `schemaModules/`.
- Additional schema-adjacent files in those directories: `schema/fragment_structure.css`, `schemaModules/atom.rnc`, and `schemaModules/mathml2/newMergedSchema - Shortcut.lnk`.
- No root `LICENSE`, `COPYING`, or `NOTICE` file was present in the inspected snapshot. The reuse basis recorded by this project is the official legislation.gov.uk reuse statement (OGL v3.0), not a GitHub licence badge.

The upstream README states that the schemas describe UK legislation. Its `schema/legislation.xsd` top-level schema includes `schemaLegislationCore.xsd`; that file and the imported/included module graph must be retained together. A one-file copy is not a valid vendoring strategy.

## Candidate XSD files

```text
schema/en.xsd
schema/fragment.xsd
schema/impactAssessment.xsd
schema/legislation.xsd
schema/publicationLog.xsd
schema/schemaENcommentary.xsd
schema/schemaENcontents.xsd
schema/schemaENdivisions.xsd
schema/schemaENincludes.xsd
schema/schemaENmain.xsd
schema/schemaENmetadata.xsd
schema/schemaENtypes.xsd
schema/schemaIAmetadata.xsd
schema/schemaLegislationAmendments.xsd
schema/schemaLegislationAttributes.xsd
schema/schemaLegislationBoxGroup.xsd
schema/schemaLegislationCommon.xsd
schema/schemaLegislationCommonAttributes.xsd
schema/schemaLegislationContents.xsd
schema/schemaLegislationContentsEU.xsd
schema/schemaLegislationCore.xsd
schema/schemaLegislationEffectIncludes.xsd
schema/schemaLegislationEffects.xsd
schema/schemaLegislationExplanatoryNotes.xsd
schema/schemaLegislationForm.xsd
schema/schemaLegislationIncludes.xsd
schema/schemaLegislationMain.xsd
schema/schemaLegislationMainEU.xsd
schema/schemaLegislationMetadata.xsd
schema/schemaLegislationMetadataEU.xsd
schema/schemaLegislationNumberedSections.xsd
schema/schemaLegislationPrelims.xsd
schema/schemaLegislationPrelimsEU.xsd
schema/schemaLegislationSemantics.xsd
schema/schemaLegislationSignature.xsd
schema/schemaLegislationStructure.xsd
schema/schemaLegislationStructureEU.xsd
schema/schemaLegislationTypes.xsd
schemaModules/atom.xsd
schemaModules/dc.xsd
schemaModules/dcmitype.xsd
schemaModules/dcterms.xsd
schemaModules/errors.xsd
schemaModules/local.xsd
schemaModules/mathml2/common/common-attribs.xsd
schemaModules/mathml2/common/math.xsd
schemaModules/mathml2/common/xlink-href.xsd
schemaModules/mathml2/content/arith.xsd
schemaModules/mathml2/content/calculus.xsd
schemaModules/mathml2/content/common-attrib.xsd
schemaModules/mathml2/content/constants.xsd
schemaModules/mathml2/content/constructs.xsd
schemaModules/mathml2/content/elementary-functions.xsd
schemaModules/mathml2/content/functions.xsd
schemaModules/mathml2/content/linear-algebra.xsd
schemaModules/mathml2/content/logic.xsd
schemaModules/mathml2/content/relations.xsd
schemaModules/mathml2/content/semantics.xsd
schemaModules/mathml2/content/sets.xsd
schemaModules/mathml2/content/statistics.xsd
schemaModules/mathml2/content/tokens.xsd
schemaModules/mathml2/content/vector-calculus.xsd
schemaModules/mathml2/mathml2.xsd
schemaModules/mathml2/presentation/action.xsd
schemaModules/mathml2/presentation/characters.xsd
schemaModules/mathml2/presentation/common-attribs.xsd
schemaModules/mathml2/presentation/common-types.xsd
schemaModules/mathml2/presentation/error.xsd
schemaModules/mathml2/presentation/layout.xsd
schemaModules/mathml2/presentation/scripts.xsd
schemaModules/mathml2/presentation/space.xsd
schemaModules/mathml2/presentation/style.xsd
schemaModules/mathml2/presentation/table.xsd
schemaModules/mathml2/presentation/tokens.xsd
schemaModules/namespace.xsd
schemaModules/schemaAcronymsAbbreviations.xsd
schemaModules/schemaBasicInline.xsd
schemaModules/schemaChanges.xsd
schemaModules/schemaCitations.xsd
schemaModules/schemaCommentary.xsd
schemaModules/schemaCommon.xsd
schemaModules/schemaCommonElements.xsd
schemaModules/schemaCommonNonEdit.xsd
schemaModules/schemaDerivedTypes.xsd
schemaModules/schemaEmphasis.xsd
schemaModules/schemaExtract.xsd
schemaModules/schemaFigure.xsd
schemaModules/schemaFootnote.xsd
schemaModules/schemaFormatting.xsd
schemaModules/schemaFormula.xsd
schemaModules/schemaIncludedDocument.xsd
schemaModules/schemaLinks.xsd
schemaModules/schemaLists.xsd
schemaModules/schemaMarginnote.xsd
schemaModules/schemaNote.xsd
schemaModules/schemaResources.xsd
schemaModules/schemaStrike.xsd
schemaModules/schemaTable-XHTML.xsd
schemaModules/schemaTableAttributes-FO.xsd
schemaModules/schemaTableTypes.xsd
schemaModules/schemaTabular.xsd
schemaModules/schemaVersion.xsd
schemaModules/ukGovErrors.xsd
schemaModules/xhtml.xsd
schemaModules/xml.xsd
```

## Confirmed first-hop dependency edges

A source inspection at the pinned commit confirms these first-hop edges for the selected top-level schema:

- `schema/legislation.xsd` includes `schema/schemaLegislationCore.xsd`.
- `schema/schemaLegislationCore.xsd` includes `schema/schemaLegislationIncludes.xsd`, `schema/schemaLegislationMain.xsd`, `schema/schemaLegislationExplanatoryNotes.xsd`, `schema/schemaLegislationCommon.xsd`, and `schemaModules/schemaCommonNonEdit.xsd`.
- The same core schema imports `schemaModules/errors.xsd` and `schema/schemaLegislationMetadata.xsd`.
- The first-hop files themselves reference further modules. For example, `schemaLegislationIncludes.xsd` references the legislation type, attribute, EU, structure, semantics, content, amendment, form, citation and preliminary modules, plus shared modules for inline content, lists, formulae, figures, tables, resources, notes and related structures. `schemaLegislationMetadata.xsd` references metadata-EU, common, Dublin Core, Atom, namespace and government-error modules.

This confirms that the primary schema is a multi-file graph, not a standalone XSD. It is **not** a complete recursive closure: every nested include/import must still be resolved against the pinned tree, and each reachable file still needs its own notice and redistribution decision. The 105-file candidate list above remains an inventory, not a claim that all files are required.

See [DEPENDENCY-TRACE.md](./DEPENDENCY-TRACE.md) for the inspected local include/import edges, the MathML branch references, and the external XML schema reference. This is a more detailed trace, but it still does not claim recursive closure completion.

## Dependency and rights review findings

1. **CLML is UK-specific.** The upstream README describes the schema as intended for UK legislation. Keep the upstream namespace and schema unchanged; use the Pakistan companion profile as a separate metadata contract.
2. **MathML is a distinct rights surface.** The inspected `schemaModules/mathml2/mathml2.xsd` carries a W3C copyright notice and points to W3C legal terms. Do not assume the Crown copyright/OGL statement alone settles rights in every embedded third-party standard.
3. **Other standards require attribution review.** The candidate module set includes Atom, Dublin Core, XHTML, XML and related modules. Record each upstream notice and applicable licence before redistribution; do not infer terms from filenames or namespace ownership.
4. **Do not vendor the whole repository.** `schemaDoc/` contains documentation assets and sample XML, including UK legislative examples; `xprocValidate/` and `xmetal/` are ancillary tooling/configuration. They are not required merely to compile the primary legislation XSD and should not be copied into this project by default.
5. **No live validation claim.** This inventory records the immutable source tree and candidate files. It does not yet establish the full transitive dependency closure, third-party licence clearance, or a successful offline compilation of upstream CLML.

## Gate before vendoring

- Resolve all local include/import references for the selected top-level schema(s), including MathML and XML/XHTML modules.
- Record each dependency's path, upstream blob SHA, copyright header, licence/notice URL and redistribution decision.
- Exclude any module whose terms are unclear until cleared or replaced with a compatible dependency.
- Copy only the complete approved dependency closure, preserve original files and notices, add Crown copyright/OGL attribution and a project-local change log.
- Store an upstream manifest with the pinned commit and per-file SHA-256 values.
- Compile each selected top-level XSD offline in CI and validate representative CLML samples from the upstream test corpus only where their own rights permit reuse.
- Do not use UK sample legislation as Pakistan fixture data; create independent synthetic Pakistan documents for the Pakistan profile.

This is a first-pass inventory. It intentionally does not claim that all 105 XSD files are direct dependencies of `schema/legislation.xsd`.
