from pydantic import BaseModel, ConfigDict


class BalochistanDistrictOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    district_code: str
    district_name: str
    division_name: str
    region_label: str
    data_classification: str = "SYNTHETIC"
