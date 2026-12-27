# Court e-filing sandbox

Agency owner: High Court of Balochistan / competent district judiciary and their authorised registries. The High Court publishes existing case-status, cause-list and case-management facilities. This service is an intake prototype only; it does not create an official case number, lodge a filing, accept court fees, issue notices or make judicial decisions.

Features: draft filing intake, submit, registry scrutiny placeholder, public reference status and event history. Document manifest contains labels/references only; binary uploads and sensitive party identifiers are intentionally excluded.

Run: `pip install -r requirements.txt && uvicorn app.main:app --reload`. Set `DB_PATH` to an isolated database path and `AGENCY_TOKEN` to a strong secret before enabling registry actions. Without the token, staff actions fail closed (503).

Before live use: obtain written judiciary authorisation; agree filing rules, court/jurisdiction taxonomy, e-signature, fee collection, document evidence, service of process, retention, accessibility, audit, CMS integration and disaster recovery. Never represent a sandbox receipt as proof of filing.


## Citizen portal and proposed integration

The responsive pilot portal is served at `/`; it supports synthetic filing intake and status lookup. A portal receipt is not a court filing. See [`integration-contract.yaml`](integration-contract.yaml) for a proposed judiciary interface only. No court case-management system is connected.
