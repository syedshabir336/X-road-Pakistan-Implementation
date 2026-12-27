# Balochistan vehicle transfer sandbox

Agency owner: Government of Balochistan Excise, Taxation and Anti-Narcotics Department / relevant Motor Registration Authority. The Department's published process requires seller and purchaser documentation and biometric verification by both parties, including through NADRA e-Sahulat or district Excise offices. This prototype has no connection to those systems.

Features: synthetic transfer request, pending-biometric state, Excise review placeholder and audit events. Applicants cannot self-assert biometrics. The approval route is deliberately blocked until verified provider events and an authorised Excise integration exist.

Run: `pip install -r requirements.txt && uvicorn app.main:app --reload`. Set isolated `DB_PATH` and strong `AGENCY_TOKEN`; staff review actions fail closed without it.

Before live use: obtain Department/MRA approval; integrate verified biometric events for both seller and buyer, vehicle database checks, tax/fee assessment, arrears/theft/lien checks, cross-province arrival reporting, registration certificate issuance, appeals and tamper-evident audit. A prototype receipt is not proof of ownership transfer.
