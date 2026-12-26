import os
from contextlib import asynccontextmanager
from fastapi import Depends, FastAPI, HTTPException
from fastapi.responses import JSONResponse
from sqlalchemy import create_engine, select, text
from sqlalchemy.orm import Session, sessionmaker
from .punjab_models import PunjabBase, PunjabDistrictEntry
from .punjab_schemas import PunjabDistrictOut
from .punjab_seed import seed_punjab_directory
from .punjab_xroad_openapi import PUNJAB_XROAD_OPENAPI

DATABASE_URL = os.getenv("PUNJAB_DATABASE_URL", "sqlite:///./punjab_synthetic.db")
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
    PunjabBase.metadata.create_all(bind=engine)
    with SessionLocal() as db:
        seed_punjab_directory(db)
    yield

app = FastAPI(
    title="Punjab Provincial Services — Synthetic Directory",
    version="0.1.0",
    description="Independent citizen-led proof of concept. Fictional directory data only; not connected to Punjab Government systems or official records.",
    lifespan=lifespan,
)

@app.get("/xroad/openapi.json", include_in_schema=False)
def xroad_openapi_description():
    return JSONResponse(content=PUNJAB_XROAD_OPENAPI)

@app.get("/health")
def health():
    return {"status": "ok", "service": "synthetic-punjab-directory", "data_classification": "SYNTHETIC"}

@app.get("/health/ready")
def readiness(db: Session = Depends(get_db)):
    try:
        db.execute(text("SELECT 1"))
    except Exception as exc:
        raise HTTPException(status_code=503, detail="Punjab directory database is not ready") from exc
    return {"status": "ready", "database": "reachable", "data_classification": "SYNTHETIC"}

@app.get("/api/v1/punjab/districts", response_model=list[PunjabDistrictOut], tags=["provincial-directory"])
def list_districts(division: str | None = None, db: Session = Depends(get_db)):
    stmt = select(PunjabDistrictEntry).order_by(PunjabDistrictEntry.district_name)
    if division:
        stmt = stmt.where(PunjabDistrictEntry.division_name.ilike(f"%{division}%"))
    return list(db.scalars(stmt).all())

@app.get("/api/v1/punjab/districts/{district_code}", response_model=PunjabDistrictOut, tags=["provincial-directory"])
def get_district(district_code: str, db: Session = Depends(get_db)):
    entry = db.get(PunjabDistrictEntry, district_code)
    if entry is None:
        raise HTTPException(status_code=404, detail="Synthetic Punjab district entry not found")
    return entry
