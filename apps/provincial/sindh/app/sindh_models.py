from sqlalchemy import String
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


class SindhBase(DeclarativeBase):
    pass


class DistrictDirectoryEntry(SindhBase):
    __tablename__ = "sindh_district_directory"

    district_code: Mapped[str] = mapped_column(String(24), primary_key=True)
    district_name: Mapped[str] = mapped_column(String(100), unique=True, index=True)
    division_name: Mapped[str] = mapped_column(String(100), index=True)
    region_label: Mapped[str] = mapped_column(String(120))
    data_classification: Mapped[str] = mapped_column(String(20), default="SYNTHETIC")
