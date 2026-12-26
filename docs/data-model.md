# Synthetic citizen data model

The initial identity service stores only fictional records.

| Field | Meaning |
|---|---|
| citizen_id | Internal synthetic record key (PK-SYN-*) |
| cnic | Reserved fictional test identifier (00000-*) |
| full_name | Invented name |
| date_of_birth | Fictional ISO date |
| gender | Demo enum value |
| province / district / tehsil | Fictional administrative assignment |
| present_address / permanent_address | Explicitly fictional addresses |
| identity_status | Demo status; initially ACTIVE |
| family_id | Synthetic family grouping key |
| data_classification | Always SYNTHETIC |

No biometric data, photographs, real identifiers, or real NADRA lookups are included. The seed operation is idempotent: it inserts the initial records only when the table is empty.
