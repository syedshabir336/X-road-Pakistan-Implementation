from sqlalchemy import select
from sqlalchemy.orm import Session

from .sindh_models import DistrictDirectoryEntry

# Fictional directory labels and records for software testing only.
SYNTHETIC_SINDH_DISTRICTS = [
    {"district_code": "SD-SYN-KHI-CENTRAL", "district_name": "Karachi Central (Demo)", "division_name": "Karachi Division (Demo)", "region_label": "Synthetic service region A"},
    {"district_code": "SD-SYN-KHI-EAST", "district_name": "Karachi East (Demo)", "division_name": "Karachi Division (Demo)", "region_label": "Synthetic service region B"},
    {"district_code": "SD-SYN-HYD", "district_name": "Hyderabad (Demo)", "division_name": "Hyderabad Division (Demo)", "region_label": "Synthetic service region C"},
    {"district_code": "SD-SYN-SUK", "district_name": "Sukkur (Demo)", "division_name": "Sukkur Division (Demo)", "region_label": "Synthetic service region D"},
    {"district_code": "SD-SYN-LRK", "district_name": "Larkana (Demo)", "division_name": "Larkana Division (Demo)", "region_label": "Synthetic service region E"},
]


def seed_sindh_directory(db: Session) -> None:
    if db.scalar(select(DistrictDirectoryEntry.district_code).limit(1)):
        return
    db.add_all(
        DistrictDirectoryEntry(**row, data_classification="SYNTHETIC")
        for row in SYNTHETIC_SINDH_DISTRICTS
    )
    db.commit()
