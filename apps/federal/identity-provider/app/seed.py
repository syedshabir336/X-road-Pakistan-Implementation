from sqlalchemy import select
from sqlalchemy.orm import Session

from .models import Citizen

# Every person and identifier below is invented for this software demonstration.
# 00000-... identifiers are reserved demo values, not issued identity numbers.
SYNTHETIC_CITIZENS = [
    dict(citizen_id="PK-SYN-000001", cnic="00000-0000000-0", full_name="Ayesha Noor",
         date_of_birth="1992-04-15", gender="FEMALE", province="Sindh",
         district="Karachi Central", tehsil="Gulberg",
         present_address="House 12, Fictional Model Colony, Karachi",
         permanent_address="House 12, Fictional Model Colony, Karachi",
         identity_status="ACTIVE", family_id="FAM-SYN-0001"),
    dict(citizen_id="PK-SYN-000002", cnic="00000-0000001-8", full_name="Hamza Ahmed",
         date_of_birth="1988-09-21", gender="MALE", province="Punjab",
         district="Lahore", tehsil="Model Town",
         present_address="Street 4, Example Residency, Lahore",
         permanent_address="Street 4, Example Residency, Lahore",
         identity_status="ACTIVE", family_id="FAM-SYN-0002"),
    dict(citizen_id="PK-SYN-000003", cnic="00000-0000002-6", full_name="Zainab Bibi",
         date_of_birth="1995-01-08", gender="FEMALE", province="Khyber Pakhtunkhwa",
         district="Peshawar", tehsil="Peshawar City",
         present_address="Plot 7, Sample Town, Peshawar",
         permanent_address="Plot 7, Sample Town, Peshawar",
         identity_status="ACTIVE", family_id="FAM-SYN-0003"),
    dict(citizen_id="PK-SYN-000004", cnic="00000-0000003-4", full_name="Dostain Ali",
         date_of_birth="1985-12-02", gender="MALE", province="Balochistan",
         district="Quetta", tehsil="Quetta City",
         present_address="House 9, Demo Enclave, Quetta",
         permanent_address="House 9, Demo Enclave, Quetta",
         identity_status="ACTIVE", family_id="FAM-SYN-0004"),
    dict(citizen_id="PK-SYN-000005", cnic="00000-0000004-2", full_name="Maryam Noor",
         date_of_birth="2001-06-30", gender="FEMALE", province="Sindh",
         district="Hyderabad", tehsil="Latifabad",
         present_address="Flat 3, Fictional Gardens, Hyderabad",
         permanent_address="Flat 3, Fictional Gardens, Hyderabad",
         identity_status="ACTIVE", family_id="FAM-SYN-0001"),
]


def seed_database(db: Session) -> None:
    existing = db.scalar(select(Citizen.citizen_id).limit(1))
    if existing:
        return
    db.add_all(Citizen(**record, data_classification="SYNTHETIC", is_seeded=True)
               for record in SYNTHETIC_CITIZENS)
    db.commit()
