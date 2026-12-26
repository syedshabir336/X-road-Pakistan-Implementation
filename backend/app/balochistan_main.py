import os
from contextlib import asynccontextmanager

from fastapi import Depends, FastAPI, HTTPException
from fastapi.responses import JSONResponse
from sqlalchemy import create_engine, select, text
from sqlalchemy.orm import Session, sessionmaker

from .balochistan_models import BalochistanBase, BalochistanDistrictEntry
from .balochistan_schemas import BalochistanDistrictOut
from .balochistan_seed import seed_balochistan_directory
from .balochistan_xroad_openapi import BALOCHISTAN_XROAD_OPENAPI


DATABASE_URL = os.getenv("BALOCHISTAN_DATABASE_URL", "sqlite:///./balochistan_synthetic.db")
CONNECT_ARGS = {"check_same_thread": False} if DATABASE_URL.startswith("sqlite") else {}
engine = create_engine(DATABASE_URL, connect_args=CONNECT_ARGS, pool_pre_ping=True)
SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False)


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


@asynccontextmanager
async def lifespan(_: FastAPI):
    BalochistanBase.metadata.create_all(bind=engine)
    with SessionLocal() as db:
        seed_balochistan_directory(db)
    yield


app = FastAPI(
    title="Balochistan Provincial Services — Synthetic Directory",
    version="0.1.0",
    description=(
        "Independent citizen-led proof-of-concept provider. Fictional directory "
        "fixtures only; not connected to Balochistan Government departments or official records."
    ),
    lifespan=lifespan,
)


@app.get("/xroad/openapi.json", include_in_schema=False)
def xroad_openapi_description():
    return JSONResponse(content=BALOCHISTAN_XROAD_OPENAPI)


@app.get("/health")
def health():
    return {
        "status": "ok",
        "service": "synthetic-balochistan-directory",
        "data_classification": "SYNTHETIC",
    }


@app.get("/health/ready")
def readiness(db: Session = Depends(get_db)):
    try:
        db.execute(text("SELECT 1"))
    except Exception as exc:
        raise HTTPException(
            status_code=503, detail="Balochistan directory database is not ready"
        ) from exc
    return {"status": "ready", "database": "reachable", "data_classification": "SYNTHETIC"}


@app.get(
    "/api/v1/balochistan/districts",
    response_model=list[BalochistanDistrictOut],
    tags=["provincial-directory"],
)
def list_districts(division: str | None = None, db: Session = Depends(get_db)):
    stmt = select(BalochistanDistrictEntry).order_by(BalochistanDistrictEntry.district_name)
    if division:
        stmt = stmt.where(BalochistanDistrictEntry.division_name.ilike(f"%{division}%"))
    return list(db.scalars(stmt).all())


@app.get(
    "/api/v1/balochistan/districts/{district_code}",
    response_model=BalochistanDistrictOut,
    tags=["provincial-directory"],
)
def get_district(district_code: str, db: Session = Depends(get_db)):
    entry = db.get(BalochistanDistrictEntry, district_code)
    if entry is None:
        raise HTTPException(status_code=404, detail="Synthetic Balochistan district entry not found")
    return entry
