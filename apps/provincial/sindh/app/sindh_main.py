import os
from contextlib import asynccontextmanager

from fastapi import Depends, FastAPI, HTTPException
from fastapi.responses import JSONResponse
from sqlalchemy import create_engine, select, text
from sqlalchemy.orm import Session, sessionmaker

from .sindh_models import DistrictDirectoryEntry, SindhBase
from .sindh_schemas import SindhDistrictOut
from .sindh_seed import seed_sindh_directory
from .sindh_xroad_openapi import SINDH_XROAD_OPENAPI

SINDH_DATABASE_URL = os.getenv("SINDH_DATABASE_URL", "sqlite:///./sindh_synthetic.db")
_sindh_connect_args = {"check_same_thread": False} if SINDH_DATABASE_URL.startswith("sqlite") else {}
sindh_engine = create_engine(SINDH_DATABASE_URL, connect_args=_sindh_connect_args, pool_pre_ping=True)
SindhSessionLocal = sessionmaker(bind=sindh_engine, autoflush=False, autocommit=False)


def get_sindh_db():
    db = SindhSessionLocal()
    try:
        yield db
    finally:
        db.close()


@asynccontextmanager
async def lifespan(_: FastAPI):
    SindhBase.metadata.create_all(bind=sindh_engine)
    with SindhSessionLocal() as db:
        seed_sindh_directory(db)
    yield


app = FastAPI(
    title="Sindh Provincial Services — Synthetic Directory",
    version="0.1.0",
    description=(
        "Independent citizen-led proof-of-concept provider. Contains fictional directory "
        "entries only; not connected to any Sindh Government department or official records."
    ),
    lifespan=lifespan,
)


@app.get("/xroad/openapi.json", include_in_schema=False)
def xroad_openapi_description():
    return JSONResponse(content=SINDH_XROAD_OPENAPI)


@app.get("/health")
def health():
    return {"status": "ok", "service": "synthetic-sindh-directory", "data_classification": "SYNTHETIC"}


@app.get("/health/ready")
def readiness(db: Session = Depends(get_sindh_db)):
    try:
        db.execute(text("SELECT 1"))
    except Exception as exc:
        raise HTTPException(status_code=503, detail="Sindh directory database is not ready") from exc
    return {"status": "ready", "database": "reachable", "data_classification": "SYNTHETIC"}


@app.get("/api/v1/sindh/districts", response_model=list[SindhDistrictOut], tags=["provincial-directory"])
def list_districts(division: str | None = None, db: Session = Depends(get_sindh_db)):
    stmt = select(DistrictDirectoryEntry).order_by(DistrictDirectoryEntry.district_name)
    if division:
        stmt = stmt.where(DistrictDirectoryEntry.division_name.ilike(f"%{division}%"))
    return list(db.scalars(stmt).all())


@app.get(
    "/api/v1/sindh/districts/{district_code}",
    response_model=SindhDistrictOut,
    tags=["provincial-directory"],
)
def get_district(district_code: str, db: Session = Depends(get_sindh_db)):
    entry = db.get(DistrictDirectoryEntry, district_code)
    if entry is None:
        raise HTTPException(status_code=404, detail="Synthetic Sindh district entry not found")
    return entry
