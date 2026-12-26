from sqlalchemy import select
from sqlalchemy.orm import Session
from .punjab_models import PunjabDistrictEntry

SYNTHETIC_PUNJAB_DISTRICTS = [
    {"district_code": "PB-SYN-LHR", "district_name": "Lahore (Demo)", "division_name": "Lahore Division (Demo)", "region_label": "Synthetic service region A"},
    {"district_code": "PB-SYN-RWP", "district_name": "Rawalpindi (Demo)", "division_name": "Rawalpindi Division (Demo)", "region_label": "Synthetic service region B"},
    {"district_code": "PB-SYN-FAI", "district_name": "Faisalabad (Demo)", "division_name": "Faisalabad Division (Demo)", "region_label": "Synthetic service region C"},
    {"district_code": "PB-SYN-MUL", "district_name": "Multan (Demo)", "division_name": "Multan Division (Demo)", "region_label": "Synthetic service region D"},
    {"district_code": "PB-SYN-BAH", "district_name": "Bahawalpur (Demo)", "division_name": "Bahawalpur Division (Demo)", "region_label": "Synthetic service region E"},
]

def seed_punjab_directory(db: Session) -> None:
    if db.scalar(select(PunjabDistrictEntry.district_code).limit(1)):
        return
    db.add_all(PunjabDistrictEntry(**row, data_classification="SYNTHETIC") for row in SYNTHETIC_PUNJAB_DISTRICTS)
    db.commit()
