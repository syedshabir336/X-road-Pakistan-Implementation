# Balochistan Bar Council enrolment sandbox

Agency owner: Balochistan Bar Council, the statutory regulator responsible for advocate enrolment, professional regulation and discipline under the Legal Practitioners and Bar Councils Act, 1973. The Council already provides online enrolment/renewal and advocate verification. This prototype is not a replacement or an official lawyer roll.

Features: application intake using synthetic references, Bar Council decision placeholder, sandbox directory and verification endpoint. No real CNIC, degree scans or personal contact details should be entered.

Run: `pip install -r requirements.txt && uvicorn app.main:app --reload`. Configure isolated `DB_PATH` and strong `AGENCY_TOKEN`; staff decisions are disabled without it.

Before live use: obtain Council approval; integrate only with the Council's authoritative roll; define enrolment eligibility, court-wise licence classes, renewals, good-standing, suspension, discipline, privacy, appeals and public disclosure rules. A directory result from this prototype is never legal proof of authority to practise.


## Citizen portal and proposed integration

The responsive pilot portal is served at `/`; it supports synthetic enrolment intake and privacy-minimised status lookup. The sandbox directory remains non-authoritative. See [`integration-contract.yaml`](integration-contract.yaml) for a proposed Council interface only. No Bar Council system is connected.
