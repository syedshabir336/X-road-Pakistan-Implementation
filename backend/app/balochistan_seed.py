from sqlalchemy import select
from sqlalchemy.orm import Session

from .balochistan_models import BalochistanDistrictEntry


# Demonstration fixtures only. Names are illustrative and are not an official
# or authoritative district register.
SYNTHETIC_BALOCHISTAN_DISTRICTS = [
    {"district_code": "BA-SYN-QTA", "district_name": "Quetta (Demo)", "division_name": "Quetta Division (Demo)", "region_label": "Synthetic service region A"},
    {"district_code": "BA-SYN-GWD", "district_name": "Gwadar (Demo)", "division_name": "Makran Division (Demo)", "region_label": "Synthetic service region B"},
    {"district_code": "BA-SYN-KHZ", "district_name": "Khuzdar (Demo)", "division_name": "Kalat Division (Demo)", "region_label": "Synthetic service region C"},
    {"district_code": "BA-SYN-TBT", "district_name": "Turbat / Kech (Demo)", "division_name": "Makran Division (Demo)", "region_label": "Synthetic service region D"},
    {"district_code": "BA-SYN-SBI", "district_name": "Sibi (Demo)", "division_name": "Sibi Division (Demo)", "region_label": "Synthetic service region E"},
]


def seed_balochistan_directory(db: Session) -> None:
    if db.scalar(select(BalochistanDistrictEntry.district_code).limit(1)):
        return
    db.add_all(
        BalochistanDistrictEntry(**row, data_classification="SYNTHETIC")
        for row in SYNTHETIC_BALOCHISTAN_DISTRICTS
    )
    db.commit()
