# Balochistan provincial applications

Department-owned Balochistan service boundary. Initial services:
- Synthetic district-directory provider (`backend/app/balochistan_main.py`).
- Local-government civil-registration demonstrator (`backend/app/balochistan_civil_main.py`).

These services must retain separate databases, migration histories, credentials, API access policies, tests, container images, and deployment lifecycles. The civil-registration application is particularly sensitive and must not share its runtime or database with the directory provider.

Source migration and Compose/CI cutover must be performed together. The current compatibility implementations remain in `backend/app`.
