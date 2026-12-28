# Islamabad Police Citizen Portal — UI prototype

This directory contains a static, browser-only prototype for the citizen-facing portal.

## Status

- UI prototype only; not an official Islamabad Police service.
- No backend API integration.
- No authentication or identity verification.
- No network submission, persistence, tracking lookup, file upload, or notification delivery.
- All visible statuses and references are explicitly synthetic examples.

Do not enter real citizen information or evidence.

## Run locally

From this directory, run:

```bash
python -m http.server 8080
```

Open `http://localhost:8080`.

## Planned production integration

The production portal must use a separately approved OIDC provider and same-origin backend/API gateway. The browser must never be trusted for authorization. Citizen access must be scoped to the authenticated subject and server-side ownership checks. Uploads require malware scanning, file-type and size allowlists, encrypted object storage, retention controls and audited access.

See [portal implementation specification](../../../../../../docs/islamabad-police-portals-implementation.md) for the target workflows, API and security requirements.