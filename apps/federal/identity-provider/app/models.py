from sqlalchemy import Boolean, ForeignKey, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .database import Base


class Citizen(Base):
    __tablename__ = "citizens"

    citizen_id: Mapped[str] = mapped_column(String(32), primary_key=True)
    cnic: Mapped[str] = mapped_column(String(15), unique=True, index=True)
    full_name: Mapped[str] = mapped_column(String(160), index=True)
    date_of_birth: Mapped[str] = mapped_column(String(10))
    gender: Mapped[str] = mapped_column(String(20))
    province: Mapped[str] = mapped_column(String(40), index=True)
    district: Mapped[str] = mapped_column(String(80), index=True)
    tehsil: Mapped[str] = mapped_column(String(80))
    present_address: Mapped[str] = mapped_column(String(240))
    permanent_address: Mapped[str] = mapped_column(String(240))
    identity_status: Mapped[str] = mapped_column(String(20), default="ACTIVE")
    family_id: Mapped[str] = mapped_column(String(32), index=True)
    data_classification: Mapped[str] = mapped_column(String(20), default="SYNTHETIC")
    is_seeded: Mapped[bool] = mapped_column(Boolean, default=True)
