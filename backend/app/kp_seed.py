from sqlalchemy import select
from sqlalchemy.orm import Session
from .kp_models import KPDistrictEntry

SYNTHETIC_KP_DISTRICTS = [
    {"district_code": "KP-SYN-PES", "district_name": "Peshawar (Demo)", "division_name": "Peshawar Division (Demo)", "region_label": "Synthetic service region A"},
    {"district_code": "KP-SYN-MRD", "district_name": "Mardan (Demo)", "division_name": "Mardan Division (Demo)", "region_label": "Synthetic service region B"},
    {"district_code": "KP-SYN-SWT", "district_name": "Swat (Demo)", "division_name": "Malakand Division (Demo)", "region_label": "Synthetic service region C"},
    {"district_code": "KP-SYN-ABB", "district_name": "Abbottabad (Demo)", "division_name": "Hazara Division (Demo)", "region_label": "Synthetic service region D"},
    {"district_code": "KP-SYN-DIK", "district_name": "Dera Ismail Khan (Demo)", "division_name": "Dera Ismail Khan Division (Demo)", "region_label": "Synthetic service region E"},
]

def seed_kp_directory(db: Session) -> None:
    if db.scalar(select(KPDistrictEntry.district_code).limit(1)):
        return
    db.add_all(KPDistrictEntry(**row, data_classification="SYNTHETIC") for row in SYNTHETIC_KP_DISTRICTS)
    db.commit()
