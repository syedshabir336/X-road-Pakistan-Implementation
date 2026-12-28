"""National Business Registry API; synthetic implementation, not a statutory registrar."""
import os,re,json,hmac,hashlib,secrets,jwt,base64,urllib.parse,urllib.request
from datetime import datetime,timezone
from contextlib import asynccontextmanager
from uuid import uuid4
from fastapi import Depends,FastAPI,Header,HTTPException,Query,status
from sqlalchemy import create_engine,select,text,update
from sqlalchemy.exc import IntegrityError,SQLAlchemyError
from sqlalchemy.orm import Session,sessionmaker
from .business_registry_models import Business,BusinessOwner,BusinessRegistryBase,BusinessRegistryEvent,BusinessStatutoryFiling,BusinessOwnershipChange,BusinessRegistryRegistrarCredential,BusinessRegistryCredentialAuditEvent
from .business_registry_jurisdictions import list_jurisdictions
from .business_registry_schemas import BusinessCreate,BusinessOut,BusinessWorkflowAction,PublicBusinessOut,StatutoryFilingCreate,StatutoryFilingDecision,StatutoryFilingOut,OwnershipChangeCreate,OwnershipChangeDecision,OwnershipChangeOut,RegistrarCredentialCreate,RegistrarCredentialIssued,RegistrarCredentialOut
DATABASE_URL=os.getenv("BUSINESS_REGISTRY_DATABASE_URL","sqlite:///./business_registry_synthetic.db")
CONNECT_ARGS={"check_same_thread":False} if DATABASE_URL.startswith("sqlite") else {}
engine=create_engine(DATABASE_URL,connect_args=CONNECT_ARGS,pool_pre_ping=True)
SessionLocal=sessionmaker(bind=engine,autoflush=False,autocommit=False)
ENTITY_AUTHORITIES={"PRIVATE_LIMITED":"FEDERAL_SECP","SINGLE_MEMBER_COMPANY":"FEDERAL_SECP","PUBLIC_LIMITED":"FEDERAL_SECP","SECTION_42_COMPANY":"FEDERAL_SECP","FOREIGN_COMPANY":"FEDERAL_SECP","LIMITED_LIABILITY_PARTNERSHIP":"FEDERAL_SECP","PARTNERSHIP_FIRM":"PROVINCIAL_REGISTRAR","SOLE_PROPRIETORSHIP":"PROVINCIAL_REGISTRAR"}
PROVINCES={"PUNJAB","SINDH","KHYBER_PAKHTUNKHWA","BALOCHISTAN","ISLAMABAD_CAPITAL_TERRITORY","GILGIT_BALTISTAN","AZAD_JAMMU_AND_KASHMIR"}
TRANSITIONS={"SUBMITTED":{"UNDER_REVIEW","REJECTED"},"UNDER_REVIEW":{"ACTIVE","REJECTED"},"ACTIVE":{"SUSPENDED","DISSOLVED"},"SUSPENDED":{"ACTIVE","DISSOLVED"}}
PREFIX={"FEDERAL_SECP":"PK-FBR","PROVINCIAL_REGISTRAR":"PK-PBR"}
OIDC_REQUIRED=os.getenv("OIDC_REQUIRED","false").lower()=="true"
OIDC_ISSUER=os.getenv("OIDC_ISSUER","http://localhost:8088/oidc")
OIDC_AUDIENCE=os.getenv("OIDC_API_AUDIENCE","pakistan-xroad-apis")
OIDC_JWKS_URL=os.getenv("OIDC_JWKS_URL","http://oidc-provider:8000/.well-known/jwks.json")
OIDC_JWKS=jwt.PyJWKClient(OIDC_JWKS_URL,cache_keys=True,lifespan=300)
OIDC_INTROSPECTION_REQUIRED=os.getenv("OIDC_INTROSPECTION_REQUIRED","true").lower()=="true"
OIDC_INTROSPECTION_URL=os.getenv("OIDC_INTROSPECTION_URL","http://oidc-provider:8000/introspect")
OIDC_INTROSPECTION_CLIENT_ID=os.getenv("OIDC_INTROSPECTION_CLIENT_ID","")
OIDC_INTROSPECTION_CLIENT_SECRET=os.getenv("OIDC_INTROSPECTION_CLIENT_SECRET","")
def oidc_session_is_active(raw):
    if not OIDC_INTROSPECTION_REQUIRED: return True
    if not OIDC_INTROSPECTION_CLIENT_ID or not OIDC_INTROSPECTION_CLIENT_SECRET: return False
    try:
        credentials=base64.b64encode((OIDC_INTROSPECTION_CLIENT_ID+":"+OIDC_INTROSPECTION_CLIENT_SECRET).encode()).decode()
        body=urllib.parse.urlencode({"token":raw}).encode()
        request=urllib.request.Request(OIDC_INTROSPECTION_URL,data=body,headers={"Authorization":"Basic "+credentials,"Content-Type":"application/x-www-form-urlencoded","Accept":"application/json"})
        with urllib.request.urlopen(request,timeout=2) as response:
            content_type=response.headers.get("Content-Type","").split(";",1)[0].strip().lower()
            if content_type!="application/json": return False
            payload=response.read(65537)
            if len(payload)>65536: return False
            result=json.loads(payload.decode("utf-8"))
        if not isinstance(result,dict): return False
        return result.get("active") is True
    except Exception:
        return False
def verified_oidc(authorization:str|None):
    if not authorization or not authorization.startswith("Bearer "): raise HTTPException(status_code=401,detail="OIDC bearer token required.")
    try:
        raw=authorization[7:]
        key=OIDC_JWKS.get_signing_key_from_jwt(raw).key
        claims=jwt.decode(raw,key,algorithms=["RS256"],issuer=OIDC_ISSUER,audience=OIDC_AUDIENCE,options={"require":["exp","iat","sub","iss","aud"]})
        if not oidc_session_is_active(raw): raise ValueError("Inactive OIDC session")
        return claims
    except Exception as exc:
        raise HTTPException(status_code=401,detail="OIDC access token validation failed.") from exc
def get_db():
    db=SessionLocal()
    try: yield db
    finally: db.close()
def require_business_applicant(authorization:str|None=Header(default=None)):
    """Require an authenticated applicant; anonymous mode is an explicit local-demo opt-in."""
    if OIDC_REQUIRED:
        claims=verified_oidc(authorization)
        roles=claims.get("roles",[])
        subject=claims.get("sub")
        if not isinstance(roles,list) or not all(isinstance(role,str) for role in roles):
            raise HTTPException(status_code=403,detail="Business applicant role required.")
        if not set(roles).intersection({"CITIZEN","BUSINESS_APPLICANT"}):
            raise HTTPException(status_code=403,detail="Business applicant role required.")
        if not isinstance(subject,str) or not subject:
            raise HTTPException(status_code=403,detail="Business applicant identity is incomplete.")
        return {"applicant_reference":subject,"demo":False}
    if os.getenv("BUSINESS_REGISTRY_ALLOW_UNAUTHENTICATED_DEMO","false").lower()=="true":
        return {"applicant_reference":None,"demo":True}
    raise HTTPException(status_code=503,detail="Applicant authentication is disabled. Configure OIDC or explicitly enable the loopback-only synthetic demo mode.")

def authorize_business_applicant(actor:dict,business:Business):
    if actor.get("demo"):
        return
    if business.applicant_reference!=actor.get("applicant_reference"):
        # Do not disclose whether another applicant's business identifier exists.
        raise HTTPException(status_code=404,detail="Business application not found.")
def require_registrar_key(x_registry_admin_key:str|None=Header(default=None),authorization:str|None=Header(default=None),db:Session=Depends(get_db)):
    if OIDC_REQUIRED:
        claims=verified_oidc(authorization)
        roles=claims.get("roles",[]); authority=claims.get("authority"); province=claims.get("province")
        if not isinstance(roles,list) or not all(isinstance(role,str) for role in roles) or not set(roles).intersection({"REGISTRAR","SUPERVISOR","AUDITOR"}): raise HTTPException(status_code=403,detail="Business-registry registrar role required.")
        if authority not in {"FEDERAL_SECP","PROVINCIAL_REGISTRAR"}: raise HTTPException(status_code=403,detail="Business-registry authority claim required.")
        if authority=="PROVINCIAL_REGISTRAR" and province not in PROVINCES: raise HTTPException(status_code=403,detail="Valid provincial jurisdiction claim required.")
        if authority=="FEDERAL_SECP" and province is not None: raise HTTPException(status_code=403,detail="Federal registrar cannot carry a provincial scope.")
        return {"registrar_id":claims.get("registrar_id") or claims.get("actor_id") or claims["sub"],"authority":authority,"province":province,"roles":roles,"legacy":False}
    if x_registry_admin_key:
        # Managed credentials are checked first so a broken transitional JSON setting
        # cannot prevent a valid database-issued credential from authenticating.
        pepper=os.getenv("BUSINESS_REGISTRY_CREDENTIAL_PEPPER")
        if pepper:
            digest=hmac.new(pepper.encode(),x_registry_admin_key.encode(),hashlib.sha256).hexdigest()
            stored=db.scalar(select(BusinessRegistryRegistrarCredential).where(BusinessRegistryRegistrarCredential.key_hash==digest))
            if stored is not None:
                now=datetime.now(timezone.utc)
                expiry=stored.expires_at
                if expiry is not None:
                    expiry=expiry.replace(tzinfo=timezone.utc) if expiry.tzinfo is None else expiry.astimezone(timezone.utc)
                if stored.revoked_at is not None or (expiry is not None and expiry<=now):
                    raise HTTPException(status_code=401,detail="Registrar credential is expired or revoked.")
                return {"registrar_id":stored.registrar_id,"authority":stored.authority,"province":stored.province,"roles":stored.roles,"legacy":False}
        configured=os.getenv("BUSINESS_REGISTRY_REGISTRAR_KEYS","[]")
        try:
            credentials=json.loads(configured)
            if not isinstance(credentials,list): raise ValueError("Registrar credentials must be a JSON list.")
        except (TypeError,ValueError):
            raise HTTPException(status_code=503,detail="BUSINESS_REGISTRY_REGISTRAR_KEYS must contain a valid JSON list.")
        for item in credentials:
            if not isinstance(item,dict) or not isinstance(item.get("api_key"),str):
                continue
            if not hmac.compare_digest(x_registry_admin_key,item["api_key"]):
                continue
            required={"registrar_id","authority","roles"}
            if not required.issubset(item):
                raise HTTPException(status_code=503,detail="A registrar credential entry is incomplete.")
            registrar_id=item["registrar_id"]
            authority=item["authority"]
            roles=item["roles"]
            province=item.get("province")
            if not isinstance(registrar_id,str) or not registrar_id.strip() or len(registrar_id)>120:
                raise HTTPException(status_code=503,detail="A registrar credential has an invalid registrar_id.")
            if authority not in {"FEDERAL_SECP","PROVINCIAL_REGISTRAR"}:
                raise HTTPException(status_code=503,detail="A registrar credential has an invalid authority.")
            if not isinstance(roles,list) or not roles or not all(isinstance(role,str) for role in roles) or any(role not in {"REGISTRAR","SUPERVISOR","AUDITOR"} for role in roles) or len(set(roles))!=len(roles):
                raise HTTPException(status_code=503,detail="A registrar credential has invalid roles.")
            if authority=="PROVINCIAL_REGISTRAR" and province not in PROVINCES:
                raise HTTPException(status_code=503,detail="A provincial registrar credential requires a valid province.")
            if authority=="FEDERAL_SECP" and province is not None:
                raise HTTPException(status_code=503,detail="A federal SECP credential cannot specify a province.")
            return {"registrar_id":registrar_id.strip(),"authority":authority,"province":province,"roles":roles,"legacy":False}
        legacy=os.getenv("BUSINESS_REGISTRY_ADMIN_KEY")
        if legacy and hmac.compare_digest(x_registry_admin_key,legacy):
            return {"registrar_id":"legacy-development-registrar","authority":"*","province":None,"roles":["REGISTRAR","SUPERVISOR","AUDITOR"],"legacy":True}
    else:
        configured=os.getenv("BUSINESS_REGISTRY_REGISTRAR_KEYS","[]")
        try:
            credentials=json.loads(configured)
            if not isinstance(credentials,list): raise ValueError("Registrar credentials must be a JSON list.")
        except (TypeError,ValueError):
            raise HTTPException(status_code=503,detail="BUSINESS_REGISTRY_REGISTRAR_KEYS must contain a valid JSON list.")
        if not credentials and not os.getenv("BUSINESS_REGISTRY_ADMIN_KEY"):
            raise HTTPException(status_code=503,detail="Registrar workflow is disabled until registrar credentials are configured.")
    raise HTTPException(status_code=401,detail="Registrar authentication required.")

def authorize_registrar(actor:dict,business:Business,write:bool=True):
    allowed={"REGISTRAR","SUPERVISOR"} if write else {"REGISTRAR","SUPERVISOR","AUDITOR"}
    if not allowed.intersection(actor["roles"]):
        raise HTTPException(status_code=403,detail="Registrar role does not permit this operation.")
    if actor["authority"]!="*" and actor["authority"]!=business.registering_authority:
        raise HTTPException(status_code=403,detail="Registrar authority is outside this business's jurisdiction.")
    if actor["authority"]=="PROVINCIAL_REGISTRAR" and actor["province"]!=business.jurisdiction_province:
        raise HTTPException(status_code=403,detail="Provincial registrar is outside this business's province.")
def normalize_name(value:str)->str: return re.sub(r"\s+"," ",value).strip().casefold()
@asynccontextmanager
async def lifespan(_:FastAPI):
    # Schema ownership belongs to Alembic. The container entrypoint runs
    # `alembic upgrade head` before Uvicorn; never create tables implicitly.
    yield
app=FastAPI(title="Pakistan National Business Registry (Synthetic)",version="0.1.0",description="Federal and provincial business registry demonstrator. Not an official government or SECP service; no legally valid registration is issued.",lifespan=lifespan)

def require_provisioning_key(x_registry_provisioning_key:str|None=Header(default=None),authorization:str|None=Header(default=None)):
    if OIDC_REQUIRED:
        claims=verified_oidc(authorization)
        roles=claims.get("roles",[])
        if not isinstance(roles,list) or not all(isinstance(role,str) for role in roles) or "CREDENTIAL_ADMIN" not in roles: raise HTTPException(status_code=403,detail="Credential administration role required.")
        return claims.get("operator_id") or claims.get("actor_id") or claims["sub"]
    if not x_registry_provisioning_key:
        raise HTTPException(status_code=401,detail="Credential provisioning authorization required.")
    configured=os.getenv("BUSINESS_REGISTRY_PROVISIONERS","[]")
    try:
        operators=json.loads(configured)
        if not isinstance(operators,list):
            raise ValueError("Provisioners must be a JSON list.")
    except (TypeError,ValueError):
        raise HTTPException(status_code=503,detail="BUSINESS_REGISTRY_PROVISIONERS must contain a valid JSON list.")
    for operator in operators:
        if not isinstance(operator,dict) or not isinstance(operator.get("api_key"),str):
            continue
        if not hmac.compare_digest(x_registry_provisioning_key,operator["api_key"]):
            continue
        operator_id=operator.get("operator_id")
        roles=operator.get("roles")
        if not isinstance(operator_id,str) or not operator_id.strip() or len(operator_id)>120:
            raise HTTPException(status_code=503,detail="A provisioner has an invalid operator_id.")
        if not isinstance(roles,list) or "CREDENTIAL_ADMIN" not in roles or any(role!="CREDENTIAL_ADMIN" for role in roles):
            raise HTTPException(status_code=403,detail="Provisioner lacks credential-administration permission.")
        return operator_id.strip()
    # Transitional bootstrap key. Remove it after individually identified operators
    # have been configured; it cannot provide per-person attribution.
    expected=os.getenv("BUSINESS_REGISTRY_PROVISIONING_KEY")
    if expected and hmac.compare_digest(x_registry_provisioning_key,expected):
        return "legacy-shared-provisioner"
    if not operators and not expected:
        raise HTTPException(status_code=503,detail="Registrar credential provisioning is disabled.")
    raise HTTPException(status_code=401,detail="Credential provisioning authorization required.")

@app.post("/api/v1/business-registry/registrars/credentials",response_model=RegistrarCredentialIssued,status_code=status.HTTP_201_CREATED)
def issue_registrar_credential(payload:RegistrarCredentialCreate,provisioner:str=Depends(require_provisioning_key),db:Session=Depends(get_db)):
    pepper=os.getenv("BUSINESS_REGISTRY_CREDENTIAL_PEPPER")
    if not pepper:
        raise HTTPException(status_code=503,detail="BUSINESS_REGISTRY_CREDENTIAL_PEPPER must be configured.")
    raw_key=secrets.token_urlsafe(36)
    digest=hmac.new(pepper.encode(),raw_key.encode(),hashlib.sha256).hexdigest()
    credential=BusinessRegistryRegistrarCredential(
        credential_id=str(uuid4()),registrar_id=payload.registrar_id,authority=payload.authority,
        province=payload.province,roles=payload.roles,key_hash=digest,expires_at=payload.expires_at,
        created_by=provisioner)
    db.add(credential)
    db.add(BusinessRegistryCredentialAuditEvent(event_id=str(uuid4()),credential_id=credential.credential_id,
        action="ISSUED",operator_id=provisioner,outcome="SUCCESS"))
    db.commit(); db.refresh(credential)
    return {"credential_id":credential.credential_id,"registrar_id":credential.registrar_id,
        "authority":credential.authority,"province":credential.province,"roles":credential.roles,
        "api_key":raw_key,"expires_at":credential.expires_at}

@app.get("/api/v1/business-registry/registrars/credentials",response_model=list[RegistrarCredentialOut])
def list_registrar_credentials(provisioner:str=Depends(require_provisioning_key),db:Session=Depends(get_db)):
    records=db.scalars(select(BusinessRegistryRegistrarCredential).order_by(BusinessRegistryRegistrarCredential.created_at.desc())).all()
    return [{"credential_id":r.credential_id,"registrar_id":r.registrar_id,"authority":r.authority,
        "province":r.province,"roles":r.roles,"created_at":r.created_at,"expires_at":r.expires_at,
        "revoked_at":r.revoked_at,"revoked_by":r.revoked_by,"created_by":r.created_by} for r in records]

@app.post("/api/v1/business-registry/registrars/credentials/{credential_id}/revoke",response_model=RegistrarCredentialOut)
def revoke_registrar_credential(credential_id:str,provisioner:str=Depends(require_provisioning_key),db:Session=Depends(get_db)):
    now=datetime.now(timezone.utc)
    result=db.execute(update(BusinessRegistryRegistrarCredential)
        .where(BusinessRegistryRegistrarCredential.credential_id==credential_id,
               BusinessRegistryRegistrarCredential.revoked_at.is_(None))
        .values(revoked_at=now,revoked_by=provisioner))
    if result.rowcount != 1:
        db.rollback()
        credential=db.get(BusinessRegistryRegistrarCredential,credential_id)
        if credential is None:
            raise HTTPException(status_code=404,detail="Registrar credential not found.")
        raise HTTPException(status_code=409,detail="Registrar credential is already revoked.")
    db.add(BusinessRegistryCredentialAuditEvent(event_id=str(uuid4()),credential_id=credential_id,
        action="REVOKED",operator_id=provisioner,outcome="SUCCESS"))
    db.commit()
    credential=db.get(BusinessRegistryRegistrarCredential,credential_id)
    return {"credential_id":credential.credential_id,"registrar_id":credential.registrar_id,
        "authority":credential.authority,"province":credential.province,"roles":credential.roles,
        "created_at":credential.created_at,"expires_at":credential.expires_at,"revoked_at":credential.revoked_at,
        "revoked_by":credential.revoked_by,"created_by":credential.created_by}

@app.post("/api/v1/business-registry/registrars/credentials/{credential_id}/rotate",response_model=RegistrarCredentialIssued,status_code=status.HTTP_201_CREATED)
def rotate_registrar_credential(credential_id:str,provisioner:str=Depends(require_provisioning_key),db:Session=Depends(get_db)):
    pepper=os.getenv("BUSINESS_REGISTRY_CREDENTIAL_PEPPER")
    if not pepper:
        raise HTTPException(status_code=503,detail="BUSINESS_REGISTRY_CREDENTIAL_PEPPER must be configured.")
    current=db.get(BusinessRegistryRegistrarCredential,credential_id)
    if current is None:
        raise HTTPException(status_code=404,detail="Registrar credential not found.")
    now=datetime.now(timezone.utc)
    expiry=current.expires_at
    if expiry is not None:
        expiry=expiry.replace(tzinfo=timezone.utc) if expiry.tzinfo is None else expiry.astimezone(timezone.utc)
        if expiry<=now:
            raise HTTPException(status_code=409,detail="An expired credential cannot be rotated.")
    # Compare-and-set revocation is the concurrency guard. Only one request can
    # change revoked_at from NULL; losers cannot create a replacement credential.
    result=db.execute(update(BusinessRegistryRegistrarCredential)
        .where(BusinessRegistryRegistrarCredential.credential_id==credential_id,
               BusinessRegistryRegistrarCredential.revoked_at.is_(None))
        .values(revoked_at=now,revoked_by=provisioner))
    if result.rowcount != 1:
        db.rollback()
        raise HTTPException(status_code=409,detail="Credential was already rotated or revoked.")
    raw_key=secrets.token_urlsafe(36)
    digest=hmac.new(pepper.encode(),raw_key.encode(),hashlib.sha256).hexdigest()
    replacement=BusinessRegistryRegistrarCredential(
        credential_id=str(uuid4()),registrar_id=current.registrar_id,authority=current.authority,
        province=current.province,roles=current.roles,key_hash=digest,expires_at=current.expires_at,
        created_by=provisioner)
    db.add(replacement)
    db.add(BusinessRegistryCredentialAuditEvent(event_id=str(uuid4()),credential_id=credential_id,
        action="ROTATED",operator_id=provisioner,outcome="SUCCESS",related_credential_id=replacement.credential_id))
    db.add(BusinessRegistryCredentialAuditEvent(event_id=str(uuid4()),credential_id=replacement.credential_id,
        action="ISSUED",operator_id=provisioner,outcome="SUCCESS",related_credential_id=credential_id))
    try:
        db.commit()
    except Exception:
        db.rollback()
        raise
    db.refresh(replacement)
    return {"credential_id":replacement.credential_id,"registrar_id":replacement.registrar_id,
        "authority":replacement.authority,"province":replacement.province,"roles":replacement.roles,
        "api_key":raw_key,"expires_at":replacement.expires_at}

@app.get("/api/v1/business-registry/registrars/credential-audit")
def list_registrar_credential_audit(provisioner:str=Depends(require_provisioning_key),db:Session=Depends(get_db)):
    events=db.scalars(select(BusinessRegistryCredentialAuditEvent)
        .order_by(BusinessRegistryCredentialAuditEvent.occurred_at.desc())).all()
    return [{"event_id":e.event_id,"credential_id":e.credential_id,"action":e.action,
        "operator_id":e.operator_id,"occurred_at":e.occurred_at,"outcome":e.outcome,
        "related_credential_id":e.related_credential_id} for e in events]

@app.get("/health/ready")
def readiness(db:Session=Depends(get_db)):
    try:
        db.execute(text("SELECT 1"))
    except SQLAlchemyError:
        raise HTTPException(status_code=503,detail="Business registry database is unavailable.")
    return {"status":"ready","service":"national-business-registry","data_classification":"SYNTHETIC"}
@app.get("/api/v1/business-registry/entity-types")
def entity_types(): return [{"entity_type":k,"registering_authority":v} for k,v in ENTITY_AUTHORITIES.items()]

@app.get("/api/v1/business-registry/jurisdictions")
def business_registry_jurisdictions():
    """Expose versioned policy references; this endpoint does not confer authority."""
    return list_jurisdictions()
def require_persistent_applicant(actor:dict):
    """Dashboard access requires a stable authenticated subject, never demo identity."""
    if actor.get("demo") or not actor.get("applicant_reference"):
        raise HTTPException(status_code=503,detail="Applicant dashboard requires an authenticated OIDC identity.")
    return actor["applicant_reference"]

@app.get("/api/v1/business-registry/my/businesses",response_model=list[BusinessOut])
def list_my_businesses(
    limit:int=Query(default=20,ge=1,le=100),
    offset:int=Query(default=0,ge=0),
    actor:dict=Depends(require_business_applicant),
    db:Session=Depends(get_db),
):
    applicant_reference=require_persistent_applicant(actor)
    return db.scalars(
        select(Business)
        .where(Business.applicant_reference==applicant_reference)
        .order_by(Business.created_at.desc(),Business.business_id)
        .offset(offset)
        .limit(limit)
    ).all()

@app.get("/api/v1/business-registry/my/businesses/{business_id}",response_model=BusinessOut)
def get_my_business(business_id:str,actor:dict=Depends(require_business_applicant),db:Session=Depends(get_db)):
    require_persistent_applicant(actor)
    business=db.get(Business,business_id)
    if business is None:
        raise HTTPException(status_code=404,detail="Business application not found.")
    authorize_business_applicant(actor,business)
    return business

@app.get("/api/v1/business-registry/my/businesses/{business_id}/filings",response_model=list[StatutoryFilingOut])
def list_my_business_filings(business_id:str,actor:dict=Depends(require_business_applicant),db:Session=Depends(get_db)):
    require_persistent_applicant(actor)
    business=db.get(Business,business_id)
    if business is None:
        raise HTTPException(status_code=404,detail="Business application not found.")
    authorize_business_applicant(actor,business)
    return db.scalars(
        select(BusinessStatutoryFiling)
        .where(BusinessStatutoryFiling.business_id==business_id)
        .order_by(BusinessStatutoryFiling.created_at.desc(),BusinessStatutoryFiling.filing_id)
    ).all()

@app.get("/api/v1/business-registry/my/businesses/{business_id}/ownership-changes",response_model=list[OwnershipChangeOut])
def list_my_ownership_changes(business_id:str,actor:dict=Depends(require_business_applicant),db:Session=Depends(get_db)):
    require_persistent_applicant(actor)
    business=db.get(Business,business_id)
    if business is None:
        raise HTTPException(status_code=404,detail="Business application not found.")
    authorize_business_applicant(actor,business)
    return db.scalars(
        select(BusinessOwnershipChange)
        .where(BusinessOwnershipChange.business_id==business_id)
        .order_by(BusinessOwnershipChange.created_at.desc(),BusinessOwnershipChange.change_id)
    ).all()

@app.post("/api/v1/business-registry/businesses",response_model=BusinessOut,status_code=status.HTTP_201_CREATED)
def reserve_business_name(payload:BusinessCreate,actor:dict=Depends(require_business_applicant),db:Session=Depends(get_db)):
    authority=ENTITY_AUTHORITIES[payload.entity_type]
    if authority=="PROVINCIAL_REGISTRAR" and not payload.jurisdiction_province: raise HTTPException(status_code=422,detail="Provincial entity types require a jurisdiction_province.")
    normalized=normalize_name(payload.name)
    if db.scalar(select(Business.business_id).where(Business.name_normalized==normalized)): raise HTTPException(status_code=409,detail="A business name reservation or registration already exists.")
    business=Business(business_id=str(uuid4()),name=payload.name.strip(),name_normalized=normalized,entity_type=payload.entity_type,registering_authority=authority,jurisdiction_province=payload.jurisdiction_province,registered_address=payload.registered_address,district=payload.district,business_activity=payload.business_activity,email=payload.email,phone=payload.phone,applicant_reference=payload.applicant_reference if actor["demo"] else actor["applicant_reference"],status="NAME_RESERVED")
    db.add(business); db.flush()
    for owner in payload.owners:
        db.add(BusinessOwner(owner_id=str(uuid4()),business_id=business.business_id,full_name=owner.full_name,identity_reference=owner.identity_reference,role=owner.role,ownership_percent=owner.ownership_percent,is_beneficial_owner=owner.is_beneficial_owner))
    db.add(BusinessRegistryEvent(event_id=str(uuid4()),business_id=business.business_id,event_type="NAME_RESERVED",previous_status=None,new_status="NAME_RESERVED",actor=business.applicant_reference,note="Synthetic reservation created."))
    try: db.commit()
    except IntegrityError:
        db.rollback(); raise HTTPException(status_code=409,detail="A business name reservation or registration already exists.")
    db.refresh(business); return business
@app.post("/api/v1/business-registry/businesses/{business_id}/submit",response_model=BusinessOut)
def submit_business(business_id:str,actor:dict=Depends(require_business_applicant),db:Session=Depends(get_db)):
    business=db.get(Business,business_id)
    if business is None: raise HTTPException(status_code=404,detail="Business application not found.")
    authorize_business_applicant(actor,business)
    if business.status!="NAME_RESERVED": raise HTTPException(status_code=409,detail="Only a reserved name can be submitted.")
    previous=business.status; business.status="SUBMITTED"
    db.add(BusinessRegistryEvent(event_id=str(uuid4()),business_id=business_id,event_type="APPLICATION_SUBMITTED",previous_status=previous,new_status=business.status,actor=business.applicant_reference))
    db.commit(); db.refresh(business); return business
@app.post("/api/v1/business-registry/businesses/{business_id}/workflow",response_model=BusinessOut)
def progress_business(business_id:str,action:BusinessWorkflowAction,actor:dict=Depends(require_registrar_key),db:Session=Depends(get_db)):
    business=db.get(Business,business_id)
    if business is None: raise HTTPException(status_code=404,detail="Business application not found.")
    if action.action not in TRANSITIONS.get(business.status,set()): raise HTTPException(status_code=409,detail=f"Invalid transition from {business.status} to {action.action}.")
    authorize_registrar(actor,business,write=True)
    previous=business.status; business.status=action.action
    if action.action=="ACTIVE": business.registration_number=f"{PREFIX[business.registering_authority]}-{uuid4().hex[:12].upper()}"
    db.add(BusinessRegistryEvent(event_id=str(uuid4()),business_id=business_id,event_type="STATUS_CHANGED",previous_status=previous,new_status=business.status,actor=actor["registrar_id"],note=action.note))
    db.commit(); db.refresh(business); return business
@app.get("/api/v1/business-registry/businesses/{business_id}",response_model=BusinessOut)
def get_business(business_id:str,actor:dict=Depends(require_registrar_key),db:Session=Depends(get_db)):
    business=db.get(Business,business_id)
    if business is None: raise HTTPException(status_code=404,detail="Business application not found.")
    authorize_registrar(actor,business,write=False)
    return business
@app.get("/api/v1/business-registry/verify/{registration_number}",response_model=PublicBusinessOut)
def verify_business(registration_number:str,db:Session=Depends(get_db)):
    business=db.scalar(select(Business).where(Business.registration_number==registration_number))
    if business is None or business.status!="ACTIVE": raise HTTPException(status_code=404,detail="No active business registration found.")
    return business
@app.get("/api/v1/business-registry/search",response_model=list[PublicBusinessOut])
def search_businesses(q:str=Query(min_length=2,max_length=100),limit:int=Query(default=20,ge=1,le=100),db:Session=Depends(get_db)):
    return db.scalars(select(Business).where(Business.status=="ACTIVE",Business.name.ilike(f"%{q.strip()}%")).order_by(Business.name).limit(limit)).all()


from .business_registry_partnerships import create_partnership_router

app.include_router(create_partnership_router(get_db, require_business_applicant, require_registrar_key))

from .business_registry_xroad_openapi import BUSINESS_REGISTRY_XROAD_OPENAPI

@app.get("/xroad/openapi.json", include_in_schema=False)
def xroad_openapi():
    return BUSINESS_REGISTRY_XROAD_OPENAPI

@app.post("/api/v1/business-registry/businesses/{business_id}/filings",response_model=StatutoryFilingOut,status_code=status.HTTP_201_CREATED)
def submit_statutory_filing(business_id:str,payload:StatutoryFilingCreate,actor:dict=Depends(require_business_applicant),db:Session=Depends(get_db)):
    business=db.get(Business,business_id)
    if business is None: raise HTTPException(status_code=404,detail="Business application not found.")
    authorize_business_applicant(actor,business)
    if business.status!="ACTIVE": raise HTTPException(status_code=409,detail="Statutory filings are accepted only for active registrations.")
    filing=BusinessStatutoryFiling(filing_id=str(uuid4()),business_id=business_id,filing_type=payload.filing_type,reporting_period=payload.reporting_period,details=payload.details,status="SUBMITTED",submitted_by=payload.submitted_by if actor["demo"] else actor["applicant_reference"])
    db.add(filing)
    db.add(BusinessRegistryEvent(event_id=str(uuid4()),business_id=business_id,event_type="STATUTORY_FILING_SUBMITTED",previous_status=None,new_status="SUBMITTED",actor=filing.submitted_by,note=payload.filing_type))
    db.commit(); db.refresh(filing); return filing

@app.get("/api/v1/business-registry/businesses/{business_id}/filings",response_model=list[StatutoryFilingOut])
def list_statutory_filings(business_id:str,actor:dict=Depends(require_registrar_key),db:Session=Depends(get_db)):
    business=db.get(Business,business_id)
    if business is None: raise HTTPException(status_code=404,detail="Business application not found.")
    authorize_registrar(actor,business,write=False)
    return db.scalars(select(BusinessStatutoryFiling).where(BusinessStatutoryFiling.business_id==business_id).order_by(BusinessStatutoryFiling.created_at.desc())).all()

@app.post("/api/v1/business-registry/filings/{filing_id}/decision",response_model=StatutoryFilingOut)
def decide_statutory_filing(filing_id:str,payload:StatutoryFilingDecision,actor:dict=Depends(require_registrar_key),db:Session=Depends(get_db)):
    filing=db.get(BusinessStatutoryFiling,filing_id)
    if filing is None: raise HTTPException(status_code=404,detail="Statutory filing not found.")
    business=db.get(Business,filing.business_id)
    authorize_registrar(actor,business,write=True)
    if filing.status!="SUBMITTED": raise HTTPException(status_code=409,detail="Only submitted filings can receive a registrar decision.")
    filing.status=payload.decision
    filing.registrar_note=payload.registrar_note
    filing.decided_at=datetime.now(timezone.utc)
    db.add(BusinessRegistryEvent(event_id=str(uuid4()),business_id=filing.business_id,event_type=f"STATUTORY_FILING_{payload.decision}",previous_status="SUBMITTED",new_status=payload.decision,actor=actor["registrar_id"],note=payload.registrar_note or filing.filing_type))
    db.commit(); db.refresh(filing); return filing

@app.post("/api/v1/business-registry/businesses/{business_id}/ownership-changes",response_model=OwnershipChangeOut,status_code=status.HTTP_201_CREATED)
def submit_ownership_change(business_id:str,payload:OwnershipChangeCreate,actor:dict=Depends(require_business_applicant),db:Session=Depends(get_db)):
    business=db.get(Business,business_id)
    if business is None: raise HTTPException(status_code=404,detail="Business registration not found.")
    authorize_business_applicant(actor,business)
    if business.status!="ACTIVE": raise HTTPException(status_code=409,detail="Ownership changes require an active registration.")
    if business.entity_type=="SINGLE_MEMBER_COMPANY" and len([o for o in payload.owners if o.role=="SHAREHOLDER"])!=1:
        raise HTTPException(status_code=422,detail="A single-member company requires exactly one shareholder.")
    if business.entity_type=="SOLE_PROPRIETORSHIP" and len([o for o in payload.owners if o.role=="PROPRIETOR"])!=1:
        raise HTTPException(status_code=422,detail="A sole proprietorship requires exactly one proprietor.")
    if business.entity_type=="PARTNERSHIP_FIRM" and len([o for o in payload.owners if o.role=="PARTNER"])<2:
        raise HTTPException(status_code=422,detail="A partnership firm requires at least two partners.")
    pending=db.scalar(select(BusinessOwnershipChange.change_id).where(BusinessOwnershipChange.business_id==business_id,BusinessOwnershipChange.status=="SUBMITTED"))
    if pending: raise HTTPException(status_code=409,detail="An ownership change is already awaiting registrar review.")
    next_authorized=payload.authorized_share_capital if payload.authorized_share_capital is not None else business.authorized_share_capital
    next_paid=payload.paid_up_share_capital if payload.paid_up_share_capital is not None else business.paid_up_share_capital
    if next_authorized is not None and next_paid is not None and next_paid>next_authorized:
        raise HTTPException(status_code=422,detail="Paid-up share capital cannot exceed authorized share capital.")
    current_owners=[{"full_name":o.full_name,"identity_reference":o.identity_reference,"role":o.role,"ownership_percent":o.ownership_percent,"is_beneficial_owner":o.is_beneficial_owner} for o in db.scalars(select(BusinessOwner).where(BusinessOwner.business_id==business_id)).all()]
    change=BusinessOwnershipChange(change_id=str(uuid4()),business_id=business_id,
        previous_owners=current_owners,proposed_owners=[o.model_dump() for o in payload.owners],
        authorized_share_capital=payload.authorized_share_capital,paid_up_share_capital=payload.paid_up_share_capital,
        currency=payload.currency,reason=payload.reason,status="SUBMITTED",submitted_by=payload.submitted_by if actor["demo"] else actor["applicant_reference"])
    db.add(change)
    db.add(BusinessRegistryEvent(event_id=str(uuid4()),business_id=business_id,event_type="OWNERSHIP_CHANGE_SUBMITTED",
        previous_status=None,new_status="SUBMITTED",actor=change.submitted_by,note=payload.reason))
    db.commit(); db.refresh(change); return change

@app.get("/api/v1/business-registry/businesses/{business_id}/ownership-changes",response_model=list[OwnershipChangeOut])
def list_ownership_changes(business_id:str,actor:dict=Depends(require_registrar_key),db:Session=Depends(get_db)):
    business=db.get(Business,business_id)
    if business is None: raise HTTPException(status_code=404,detail="Business registration not found.")
    authorize_registrar(actor,business,write=False)
    return db.scalars(select(BusinessOwnershipChange).where(BusinessOwnershipChange.business_id==business_id).order_by(BusinessOwnershipChange.created_at.desc())).all()

@app.post("/api/v1/business-registry/ownership-changes/{change_id}/decision",response_model=OwnershipChangeOut)
def decide_ownership_change(change_id:str,payload:OwnershipChangeDecision,actor:dict=Depends(require_registrar_key),db:Session=Depends(get_db)):
    change=db.get(BusinessOwnershipChange,change_id)
    if change is None: raise HTTPException(status_code=404,detail="Ownership change request not found.")
    business=db.get(Business,change.business_id)
    authorize_registrar(actor,business,write=True)
    if change.status!="SUBMITTED": raise HTTPException(status_code=409,detail="Only submitted ownership changes can receive a decision.")
    if payload.decision=="ACCEPTED":
        db.query(BusinessOwner).filter(BusinessOwner.business_id==business.business_id).delete(synchronize_session=False)
        for owner in change.proposed_owners:
            db.add(BusinessOwner(owner_id=str(uuid4()),business_id=business.business_id,**owner))
        if change.authorized_share_capital is not None:
            business.authorized_share_capital=change.authorized_share_capital
        if change.paid_up_share_capital is not None:
            business.paid_up_share_capital=change.paid_up_share_capital
        business.currency=change.currency
        change.status="ACCEPTED"
    else:
        change.status="REJECTED"
    change.registrar_note=payload.registrar_note
    change.decided_at=datetime.now(timezone.utc)
    db.add(BusinessRegistryEvent(event_id=str(uuid4()),business_id=business.business_id,
        event_type=f"OWNERSHIP_CHANGE_{change.status}",previous_status="SUBMITTED",new_status=change.status,
        actor=actor["registrar_id"],note=payload.registrar_note or change.reason))
    db.commit(); db.refresh(change); return change
