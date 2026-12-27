# Standalone future architecture — Pakistan X-Road

## Purpose

Build a new, independent digital public infrastructure for Pakistan. This repository is the source of its domain models, service contracts, workflows, security controls, and deployment design. It is not a connector, migration layer, or extension of any existing Pakistani government framework.

## Architectural decisions

1. **New system, new contracts.** Define project-owned identifiers, canonical data models, APIs, event semantics, audit records, and lifecycle rules. Do not adopt an external national framework's internal schema as the platform's canonical model.
2. **X-Road is the interoperability layer.** Use X-Road for authenticated member-to-member service exchange, message signing, encryption, timestamping, and audit evidence. X-Road does not supply domain rules, identity proofing, legal authority, or permission to disclose data.
3. **No live external integrations.** Do not connect to existing government portals, national databases, identity providers, education registries, payment systems, or third-party framework APIs. Any future connection requires a separate, explicitly approved architecture decision and legal basis; it is not part of this implementation.
4. **Policy sources are not integrations.** Published HEC/IBCC/board rules may be translated into locally versioned policy configuration and tests. They remain policy references only. Do not scrape, call, or synchronize authority systems at runtime.
5. **Domain autonomy.** Each federal or provincial domain owns its service, database, deployment, staff roles, and audit trail. Cross-domain access is only through explicitly published X-Road service contracts with purpose-specific ACLs.
6. **Synthetic-only development.** Use reserved synthetic identifiers and fictional records. No real citizen, student, credential, CNIC, or government data in development or test environments.
7. **Authority is not inferred.** A workflow that models HEC/IBCC or another authority's published process is a simulation. It cannot issue an official equivalence, attestation, certificate, recognition, or legal status.

## Target logical topology

```text
 Citizen / institution / agency applications
                   |
        Project-owned domain services
                   |
        Domain-owned databases and audit
                   |
       X-Road member Security Servers
                   |
      Pakistan future X-Road trust domain
                   |
       Explicit member-to-member APIs
                   |
     Other project-owned domain services
```

The Central Server, certification authority, timestamping, and other X-Road trust services form the platform's interoperability control plane. They do not replace each domain's authentication, authorisation, consent/legal-basis checks, or data governance.

## Domain and deployment rules

- Federal and provincial services remain independently deployable.
- A domain database is private to its owning service.
- No cross-domain SQL, shared database credentials, or direct ORM imports.
- Every exposed service has a versioned OpenAPI contract, data classification, purpose statement, retention rule, and X-Road access policy.
- Security Server client identity is necessary but not sufficient: the receiving service must also enforce role, purpose, record scope, and applicable legal authority.
- Audit events must record the authenticated X-Road client/member identity, local actor, purpose, operation, resource reference, outcome, and correlation identifier without logging unnecessary personal data.
- Use idempotency keys and correlation IDs for cross-domain requests. Define timeout, retry, replay protection, and error semantics per service.
- Production trust anchors, member registration, certificates, OCSP/TSA, secrets, keys/HSM, monitoring, backup, disaster recovery, incident response, and governance must be separately designed and approved.

## Education domain example

The education application is a project-owned domain service. Its HEC Deeni Asnad workflow captures a local application, policy version, declared evidence, review decision, and audit history. The HEC and IBCC rules inform the local decision checklist, but the application does not query HEC or IBCC. If a future authorised Pakistan deployment exchanges an education credential assertion with another project-owned domain, that exchange will use a narrowly scoped X-Road service contract and will not require a connection to an existing national framework.

## What this project deliberately does not do

- Integrate with or mirror any existing national identity or education framework.
- Consume live government or institutional records.
- Use a third-party national data model as its system of record.
- Treat an X-Road client certificate as proof of a person's identity or legal entitlement.
- Represent synthetic workflow approvals as official authority decisions.
- Claim government sponsorship, endorsement, statutory authority, or production readiness.

## Readiness gates

Before any production deployment: establish statutory and contractual authority; approve the national trust-domain governance model; conduct privacy and threat assessments; define data-controller/processor responsibilities; complete independent security testing; establish certificate and key lifecycle controls; approve data retention and disclosure policies; onboard each member through formal procedures; and run disaster-recovery and incident-response exercises.

Until those gates are complete, this remains a synthetic future-system reference implementation.
