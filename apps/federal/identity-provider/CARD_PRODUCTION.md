# Synthetic card production and dispatch

This module extends the existing citizen card-request workflow. It is a local demonstration only: it does not print a card, contact a courier, or issue a government identity credential.

## Lifecycle

1. A citizen submits a card request.
2. A centre supervisor approves it and uses the existing issue-card action to create a `CARD-SYN-...` reference.
3. A supervisor starts production, then marks the synthetic card produced.
4. The supervisor records dispatch and later delivery. Dispatch creates a `SHIP-SYN-...` tracking reference; no carrier integration is performed.
5. The citizen can view issued cards and their production/dispatch state at `GET /api/v1/citizens/me/cards`.

Allowed transitions are strictly enforced:

`ISSUED → IN_PRODUCTION → PRODUCED → DISPATCHED → DELIVERED`

Out-of-order transitions and repeated starts are rejected. Each transition is recorded in the existing citizen service audit log. Centre supervisors can act only on requests belonging to their centre; NADRA administrators retain cross-centre access.

## Signed QR verification

Set `SYNTHETIC_CARD_QR_SECRET` to a randomly generated secret of at least 32 bytes in each deployment before completing production. Keep it out of source control and rotate it through a planned credential-reissuance process. If it is missing or too short, card production completion fails closed with HTTP 503.

The QR token is an HMAC-SHA256 signed, URL-safe payload containing only a version, a synthetic marker, a service request reference, and the synthetic card reference. It contains no CNIC, name, date of birth, address, or other personal data. The public endpoint `GET /api/v1/cards/verify?token=...` checks the signature and current production state and returns only the synthetic card reference and status.

The token is not an official verification mechanism and must never be represented as proof of a real identity. A production-grade deployment would need managed key storage, key identifiers and rotation, revocation semantics, rate limiting, and a formal privacy/security review.

## API

| Method | Endpoint | Role |
|---|---|---|
| POST | `/api/v1/centres/card-production/{request_id}/start` | Centre supervisor / NADRA admin |
| POST | `/api/v1/centres/card-production/{request_id}/complete` | Centre supervisor / NADRA admin |
| POST | `/api/v1/centres/card-production/{request_id}/dispatch` | Centre supervisor / NADRA admin |
| POST | `/api/v1/centres/card-production/{request_id}/deliver` | Centre supervisor / NADRA admin |
| GET | `/api/v1/citizens/me/cards` | Authenticated citizen |
| GET | `/api/v1/cards/verify?token=...` | Public, signed-token verification |

The new `synthetic_card_production` table is registered with the existing SQLAlchemy metadata and is created by the app's current `create_all` startup routine. No existing table columns are altered.
