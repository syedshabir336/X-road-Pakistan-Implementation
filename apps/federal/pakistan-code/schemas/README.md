# Upstream schema dependency record

The intended upstream starting point is Crown Legislation Markup Language (CLML) schema **2.6**.

- Repository: https://github.com/legislation/clml-schema
- Reviewed upstream commit: `d267926900f40843dd75e165f47e6172c55d0a40`
- Top-level schema: `schema/legislation.xsd`
- Upstream namespace: `http://www.legislation.gov.uk/namespaces/legislation`
- Release date: 2023-06-02
- Reuse basis: Open Government Licence v3.0, as stated by the official legislation.gov.uk reuse documentation.

**Important:** this directory intentionally does not yet contain a copied CLML schema distribution and no runtime currently validates XML against CLML. The complete schema uses a large set of included/imported modules and third-party standards. A partial copy would create a misleading or broken validation contract. The first Pakistan Code increment records the upstream version and establishes the Pakistan-specific profile before the complete dependency is vendored and conformance-tested.

When vendoring:
1. Copy the complete, internally consistent upstream schema distribution and required modules at the reviewed commit.
2. Preserve all upstream file headers and notices and add the attribution in `../docs/clml-licensing-and-pakistan-profile.md`.
3. Record file checksums and the exact upstream commit.
4. Identify and separately review any third-party or dual-licensed components.
5. Keep the upstream CLML namespace and files intact; place Pakistan-specific extensions in a separate namespace.
6. Add offline schema compilation and validation tests, including fixtures for federal and provincial instrument types.

CLML's UK-specific semantics must not be treated as Pakistan law or as a complete Pakistan schema. See the profile document for the proposed mapping and safeguards.
