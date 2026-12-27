"""OIDC provider."""
import os, sqlite3, json, time, uuid, secrets, hashlib, base64, re
from pathlib import Path
from contextlib import asynccontextmanager, contextmanager
from urllib.parse import parse_qs, urlencode
import jwt
from . import mfa
from fastapi import FastAPI, Request, Response, HTTPException
from fastapi.responses import HTMLResponse, RedirectResponse, JSONResponse
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa

DB=os.getenv("OIDC_DATABASE","/data/oidc.db")
KEY=os.getenv("OIDC_SIGNING_KEY","/data/signing-key.pem")
ISSUER=os.getenv("OIDC_ISSUER","http://localhost:8088/oidc").rstrip("/")
CLIENT_ID=os.getenv("OIDC_CLIENT_ID","sehat-portal")
AUDIENCE=os.getenv("OIDC_API_AUDIENCE","pakistan-xroad-apis")
DEPLOYMENT_ENV=os.getenv("OIDC_ENVIRONMENT","development").strip().lower()
TTL=600
PRIVATE=PUBLIC=KID=None
SIGNING_PUBLIC_KEYS={}

@contextmanager
def connect():
    Path(DB).parent.mkdir(parents=True,exist_ok=True)
    c=sqlite3.connect(DB,timeout=10,isolation_level=None); c.row_factory=sqlite3.Row
    try:
        yield c
    finally:
        c.close()

def b64u(x): return base64.urlsafe_b64encode(x).rstrip(b"=").decode()
def digest(x): return hashlib.sha256(x.encode()).hexdigest()
def random_token(): return secrets.token_urlsafe(48)
def hash_password(p,s=None):
    s=s or secrets.token_bytes(16)
    return b64u(s)+":"+b64u(hashlib.scrypt(p.encode(),salt=s,n=2**14,r=8,p=1,dklen=32))
def check_password(p,v):
    try:
        a,b=v.split(":"); s=base64.urlsafe_b64decode(a+"===")
        return secrets.compare_digest(hashlib.scrypt(p.encode(),salt=s,n=2**14,r=8,p=1,dklen=32),base64.urlsafe_b64decode(b+"==="))
    except Exception: return False

def initialize():
    global PRIVATE,PUBLIC,KID
    if DEPLOYMENT_ENV in {"production","prod"}:
        raise RuntimeError("Production startup is disabled: this prototype uses SQLite and filesystem-managed signing keys and has no independently approved production deployment architecture.")
    Path(KEY).parent.mkdir(parents=True,exist_ok=True); p=Path(KEY)
    if p.exists():
        PRIVATE=serialization.load_pem_private_key(p.read_bytes(),password=None)
        os.chmod(p,0o600)
    else:
        PRIVATE=rsa.generate_private_key(public_exponent=65537,key_size=3072)
        p.write_bytes(PRIVATE.private_bytes(serialization.Encoding.PEM,serialization.PrivateFormat.PKCS8,serialization.NoEncryption()))
        os.chmod(p,0o600)
    PUBLIC=PRIVATE.public_key()
    def key_id(key):
        n=key.public_numbers().n
        return hashlib.sha256(n.to_bytes((n.bit_length()+7)//8,"big")).hexdigest()[:24]
    KID=key_id(PUBLIC)
    SIGNING_PUBLIC_KEYS.clear()
    SIGNING_PUBLIC_KEYS[KID]=PUBLIC
    for old_path in filter(None,(x.strip() for x in os.getenv("OIDC_PREVIOUS_SIGNING_KEYS","").split(","))):
        old_file=Path(old_path)
        if not old_file.is_file(): raise RuntimeError("Configured previous OIDC public key file is missing: "+old_path)
        old_key=serialization.load_pem_public_key(old_file.read_bytes())
        if not isinstance(old_key,rsa.RSAPublicKey): raise RuntimeError("Previous OIDC verification keys must be RSA public keys")
        old_kid=key_id(old_key)
        if old_kid!=KID: SIGNING_PUBLIC_KEYS[old_kid]=old_key
    with connect() as c:
        c.executescript("""
        CREATE TABLE IF NOT EXISTS users(sub TEXT PRIMARY KEY,username TEXT UNIQUE NOT NULL,name TEXT NOT NULL,password TEXT NOT NULL,roles TEXT NOT NULL,claims TEXT NOT NULL,active INTEGER NOT NULL DEFAULT 1);
        CREATE TABLE IF NOT EXISTS tickets(ticket TEXT PRIMARY KEY,client TEXT,redirect TEXT,state TEXT,nonce TEXT,challenge TEXT,scope TEXT,expires INTEGER);
        CREATE TABLE IF NOT EXISTS codes(code TEXT PRIMARY KEY,sub TEXT,client TEXT,redirect TEXT,challenge TEXT,nonce TEXT,scope TEXT,expires INTEGER,used INTEGER DEFAULT 0);
        CREATE TABLE IF NOT EXISTS refresh(token TEXT PRIMARY KEY,sub TEXT,client TEXT,scope TEXT,expires INTEGER,used INTEGER DEFAULT 0);
        CREATE TABLE IF NOT EXISTS access_sessions(jti TEXT PRIMARY KEY,sub TEXT NOT NULL,client TEXT NOT NULL,expires INTEGER NOT NULL,revoked INTEGER NOT NULL DEFAULT 0);
        CREATE TABLE IF NOT EXISTS audit(id TEXT PRIMARY KEY,sub TEXT,action TEXT,outcome TEXT,at INTEGER);
        CREATE TABLE IF NOT EXISTS login_failures(username TEXT PRIMARY KEY,failures INTEGER NOT NULL,locked_until INTEGER NOT NULL DEFAULT 0);
        CREATE TABLE IF NOT EXISTS oidc_clients(client_id TEXT PRIMARY KEY,secret_hash TEXT NOT NULL,roles TEXT NOT NULL,claims TEXT NOT NULL,active INTEGER NOT NULL DEFAULT 1);
        CREATE TABLE IF NOT EXISTS mfa_state(sub TEXT PRIMARY KEY,secret TEXT NOT NULL,enabled INTEGER NOT NULL DEFAULT 0,last_counter INTEGER NOT NULL DEFAULT -1);
        CREATE TABLE IF NOT EXISTS mfa_recovery(id INTEGER PRIMARY KEY AUTOINCREMENT,sub TEXT NOT NULL,code_hash TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS mfa_pending(id TEXT PRIMARY KEY,ticket TEXT NOT NULL,sub TEXT NOT NULL,expires INTEGER NOT NULL,attempts INTEGER NOT NULL DEFAULT 0);
        """)
    with connect() as c:
        cols={row[1] for row in c.execute("PRAGMA table_info(tickets)").fetchall()}
        if "attempts" not in cols: c.execute("ALTER TABLE tickets ADD COLUMN attempts INTEGER NOT NULL DEFAULT 0")
    clients_raw=os.getenv("OIDC_CONFIDENTIAL_CLIENTS","").strip()
    if clients_raw:
        try: clients=json.loads(clients_raw)
        except json.JSONDecodeError as exc: raise RuntimeError("OIDC_CONFIDENTIAL_CLIENTS must be valid JSON.") from exc
        if not isinstance(clients,list): raise RuntimeError("OIDC_CONFIDENTIAL_CLIENTS must be a JSON array.")
        with connect() as c:
            for item in clients:
                if not isinstance(item,dict) or not isinstance(item.get("client_id"),str) or not item["client_id"] or not isinstance(item.get("client_secret"),str) or len(item["client_secret"])<32:
                    raise RuntimeError("Confidential clients need a client_id and a 32-character client_secret.")
                roles=item.get("roles",[]); claims=item.get("claims",{})
                reserved={"iss","sub","aud","exp","iat","nbf","jti","scope","roles","client_id"}
                if not isinstance(roles,list) or not roles or not all(isinstance(role,str) and role for role in roles) or not isinstance(claims,dict) or reserved.intersection(claims):
                    raise RuntimeError("Confidential client roles or claims are invalid.")
                if not c.execute("SELECT 1 FROM oidc_clients WHERE client_id=?",(item["client_id"],)).fetchone():
                    c.execute("INSERT INTO oidc_clients VALUES(?,?,?,?,1)",(item["client_id"],hash_password(item["client_secret"]),json.dumps(sorted(set(roles))),json.dumps(claims)))
    raw=os.getenv("OIDC_BOOTSTRAP_USERS","")
    if raw:
        users=json.loads(raw)
        if not isinstance(users,list): raise RuntimeError("OIDC_BOOTSTRAP_USERS must be a JSON array")
        with connect() as c:
            for u in users:
                if not all(isinstance(u.get(k),str) and u[k] for k in ("username","password","display_name")) or len(u["password"])<12: raise RuntimeError("Bootstrap passwords must be at least 12 characters")
                roles=u.get("roles",[]); claims=u.get("claims",{})
                if not isinstance(roles,list) or not roles or not all(isinstance(role,str) and role for role in roles): raise RuntimeError("Each bootstrap account needs one or more named roles")
                reserved={"iss","sub","aud","exp","iat","nbf","jti","scope","roles"}
                if not isinstance(claims,dict) or reserved.intersection(claims): raise RuntimeError("Bootstrap claims cannot override reserved token claims")
                if not c.execute("SELECT 1 FROM users WHERE username=?",(u["username"],)).fetchone():
                    c.execute("INSERT INTO users VALUES(?,?,?,?,?,?,1)",(str(uuid.uuid4()),u["username"],u["display_name"],hash_password(u["password"]),json.dumps(sorted(set(roles))),json.dumps(claims)))

def sign(c): return jwt.encode(c,PRIVATE,algorithm="RS256",headers={"kid":KID})

def rotate_signing_key(archive_dir):
    global PRIVATE,PUBLIC,KID
    target=Path(archive_dir); target.mkdir(parents=True,exist_ok=True)
    archive=target/(KID+".pub.pem")
    if archive.exists(): raise RuntimeError("Archive already exists for current signing key")
    archive.write_bytes(PUBLIC.public_bytes(serialization.Encoding.PEM,serialization.PublicFormat.SubjectPublicKeyInfo))
    os.chmod(archive,0o644)
    new_private=rsa.generate_private_key(public_exponent=65537,key_size=3072)
    active=Path(KEY); temp=active.with_suffix(active.suffix+".new")
    temp.write_bytes(new_private.private_bytes(serialization.Encoding.PEM,serialization.PrivateFormat.PKCS8,serialization.NoEncryption()))
    os.chmod(temp,0o600); os.replace(temp,active)
    PRIVATE=new_private; PUBLIC=PRIVATE.public_key()
    n=PUBLIC.public_numbers().n
    KID=hashlib.sha256(n.to_bytes((n.bit_length()+7)//8,"big")).hexdigest()[:24]
    return str(archive),KID

def audit(sub,action,outcome):
    with connect() as c: c.execute("INSERT INTO audit VALUES(?,?,?,?,?)",(str(uuid.uuid4()),sub,action,outcome,int(time.time())))

@asynccontextmanager
async def lifespan(_):
    initialize()
    yield

app=FastAPI(title="Pakistan X-Road OIDC Provider",version="0.1.0",lifespan=lifespan)

@app.get("/health")
def health(): return {"status":"ok","classification":"SYNTHETIC"}

@app.get("/.well-known/openid-configuration")
def discovery():
    return {"issuer":ISSUER,"authorization_endpoint":ISSUER+"/authorize","token_endpoint":ISSUER+"/token","userinfo_endpoint":ISSUER+"/userinfo","introspection_endpoint":ISSUER+"/introspect","revocation_endpoint":ISSUER+"/revoke","jwks_uri":ISSUER+"/.well-known/jwks.json","response_types_supported":["code"],"subject_types_supported":["public"],"id_token_signing_alg_values_supported":["RS256"],"scopes_supported":["openid","profile","xroad.service"],"token_endpoint_auth_methods_supported":["none","client_secret_basic"],"grant_types_supported":["authorization_code","refresh_token","client_credentials"],"code_challenge_methods_supported":["S256"]}

@app.get("/.well-known/jwks.json")
def jwks():
    keys=[]
    for kid,key in SIGNING_PUBLIC_KEYS.items():
        p=key.public_numbers()
        keys.append({"kty":"RSA","use":"sig","alg":"RS256","kid":kid,"n":b64u(p.n.to_bytes((p.n.bit_length()+7)//8,"big")),"e":b64u(p.e.to_bytes((p.e.bit_length()+7)//8,"big"))})
    return {"keys":keys}

@app.get("/authorize")
def authorize(response_type:str,client_id:str,redirect_uri:str,scope:str,state:str,nonce:str,code_challenge:str,code_challenge_method:str):
    allowed=[x.strip() for x in os.getenv("OIDC_REDIRECT_URIS","http://localhost:8088/callback,http://127.0.0.1:8088/callback").split(",")]
    if response_type!="code" or client_id!=CLIENT_ID or redirect_uri not in allowed: raise HTTPException(400,"Unregistered client or redirect URI")
    if not set(scope.split()).issubset({"openid","profile"}) or "openid" not in scope.split() or code_challenge_method!="S256" or not re.fullmatch(r"[A-Za-z0-9_-]{43,128}",code_challenge) or not state or not nonce: raise HTTPException(400,"OIDC scope, state, nonce and S256 PKCE are required")
    t=random_token()
    with connect() as c: c.execute("INSERT INTO tickets(ticket,client,redirect,state,nonce,challenge,scope,expires) VALUES(?,?,?,?,?,?,?,?)",(digest(t),client_id,redirect_uri,state,nonce,code_challenge,scope,int(time.time())+300))
    return HTMLResponse(f"""<!doctype html><meta charset="utf-8"><meta name="viewport" content="width=device-width"><title>Pakistan X-Road sign in</title><h1>Pakistan X-Road</h1><p>Sign in to your prototype account</p><form method="post" action="/oidc/login"><input type="hidden" name="ticket" value="{t}"><label>Username <input name="username" autocomplete="username" required></label><label>Password <input name="password" type="password" autocomplete="current-password" required></label><button>Sign in</button></form>""")

@app.post("/login")
async def login(request:Request):
    d=await read_bounded_form(request); get=lambda k:(d.get(k) or [""])[0]
    t=get("ticket"); username=get("username"); password=get("password"); now=int(time.time())
    if not t or len(username)>120 or len(password)>1024: raise HTTPException(400,"Invalid login request")
    with connect() as c:
        ticket=c.execute("SELECT * FROM tickets WHERE ticket=? AND expires>=?",(digest(t),now)).fetchone()
        if not ticket: raise HTTPException(400,"Login request expired")
        failure=c.execute("SELECT * FROM login_failures WHERE username=?",(username,)).fetchone()
        if failure and failure["locked_until"]>now: raise HTTPException(429,"Too many sign-in attempts. Try again later.")
        user=c.execute("SELECT * FROM users WHERE username=? AND active=1",(username,)).fetchone()
        if not user or not check_password(password,user["password"]):
            count=(failure["failures"] if failure else 0)+1
            locked=now+300 if count>=5 else 0
            c.execute("INSERT INTO login_failures VALUES(?,?,?) ON CONFLICT(username) DO UPDATE SET failures=excluded.failures,locked_until=excluded.locked_until",(username,count,locked))
            c.execute("UPDATE tickets SET attempts=attempts+1 WHERE ticket=?",(digest(t),))
            audit(user["sub"] if user else None,"LOGIN","DENIED")
            if c.execute("SELECT attempts FROM tickets WHERE ticket=?",(digest(t),)).fetchone()["attempts"]>=5: c.execute("DELETE FROM tickets WHERE ticket=?",(digest(t),))
            return HTMLResponse("<h1>Sign-in failed</h1><p>Username or password is incorrect.</p>",status_code=401)
        roles=json.loads(user["roles"])
        required={x.strip().upper() for x in os.getenv("OIDC_MFA_REQUIRED_ROLES","ADMIN,SUPER_ADMIN,DEPARTMENT_ADMIN,NADRA_ADMIN,CENTRE_SUPERVISOR,REGISTRAR_ADMIN,REGISTRAR,SUPERVISOR,AUDITOR,SCHOOL_REGISTRAR,NATIONAL_ADMIN,IDENTITY_VERIFIER,CREDENTIAL_ADMIN").split(",") if x.strip()}
        state=c.execute("SELECT * FROM mfa_state WHERE sub=? AND enabled=1",(user["sub"],)).fetchone()
        if required.intersection({r.upper() for r in roles}) and not state:
            audit(user["sub"],"MFA_REQUIRED_NOT_ENROLLED","DENIED")
            return HTMLResponse("<h1>Additional security setup required</h1><p>This privileged account must be enrolled in MFA by an authorized offline administrator before sign-in.</p>",status_code=403)
        c.execute("DELETE FROM login_failures WHERE username=?",(username,))
        if state:
            pending=random_token()
            c.execute("INSERT INTO mfa_pending(id,ticket,sub,expires,attempts) VALUES(?,?,?,?,0)",(digest(pending),digest(t),user["sub"],now+180))
            audit(user["sub"],"MFA_CHALLENGE","PENDING")
            return HTMLResponse(f"""<!doctype html><meta charset="utf-8"><meta name="viewport" content="width=device-width"><title>Verify sign in</title><h1>Verify your sign in</h1><p>Enter the current code from your authenticator app, or a recovery code.</p><form method="post" action="/oidc/login/mfa"><input type="hidden" name="pending" value="{pending}"><label>Authenticator or recovery code <input name="code" inputmode="text" autocapitalize="characters" autocomplete="one-time-code" required></label><button>Verify</button></form>""")
        c.execute("DELETE FROM tickets WHERE ticket=?",(digest(t),))
        code=random_token()
        c.execute("INSERT INTO codes VALUES(?,?,?,?,?,?,?,?,0)",(digest(code),user["sub"],ticket["client"],ticket["redirect"],ticket["challenge"],ticket["nonce"],ticket["scope"],now+120))
        audit(user["sub"],"LOGIN","SUCCESS")
    return RedirectResponse(ticket["redirect"]+"?"+urlencode({"code":code,"state":ticket["state"]}),status_code=303)


@app.post("/login/mfa")
async def login_mfa(request:Request):
    d=await read_bounded_form(request); get=lambda k:(d.get(k) or [""])[0]
    pending=get("pending"); submitted=get("code").strip().replace("-","").replace(" ",""); now=int(time.time())
    if not pending or len(submitted)>32: raise HTTPException(400,"Invalid MFA request")
    with connect() as c:
        c.execute("BEGIN IMMEDIATE")
        row=c.execute("SELECT * FROM mfa_pending WHERE id=? AND expires>=?",(digest(pending),now)).fetchone()
        if not row: raise HTTPException(400,"MFA challenge expired")
        if row["attempts"]>=5:
            c.execute("DELETE FROM mfa_pending WHERE id=?",(digest(pending),))
            c.commit()
            raise HTTPException(429,"Too many MFA attempts")
        state=c.execute("SELECT * FROM mfa_state WHERE sub=? AND enabled=1",(row["sub"],)).fetchone()
        valid=False
        if state:
            secret=mfa.decrypt_secret(state["secret"])
            counter=mfa.verify_totp(secret,submitted,now=now,last_counter=state["last_counter"])
            if counter is not None:
                changed=c.execute("UPDATE mfa_state SET last_counter=? WHERE sub=? AND last_counter<?",(counter,row["sub"],counter)).rowcount
                valid=changed==1
            else:
                hashes=[x["code_hash"] for x in c.execute("SELECT code_hash FROM mfa_recovery WHERE sub=? ORDER BY id",(row["sub"],)).fetchall()]
                index=mfa.verify_recovery_code(submitted,hashes)
                if index is not None:
                    recovery=c.execute("SELECT id FROM mfa_recovery WHERE sub=? ORDER BY id LIMIT 1 OFFSET ?",(row["sub"],index)).fetchone()
                    if recovery:
                        valid=c.execute("DELETE FROM mfa_recovery WHERE id=? AND sub=?",(recovery["id"],row["sub"])).rowcount==1
        if not valid:
            c.execute("UPDATE mfa_pending SET attempts=attempts+1 WHERE id=?",(digest(pending),))
            c.execute("INSERT INTO audit VALUES(?,?,?,?,?)",(str(uuid.uuid4()),row["sub"],"MFA_VERIFY","DENIED",now))
            c.commit()
            return HTMLResponse("<h1>Verification failed</h1><p>The code is invalid, expired, or already used.</p>",status_code=401)
        ticket=c.execute("SELECT * FROM tickets WHERE ticket=? AND expires>=?",(row["ticket"],now)).fetchone()
        user=c.execute("SELECT * FROM users WHERE sub=? AND active=1",(row["sub"],)).fetchone()
        c.execute("DELETE FROM mfa_pending WHERE id=?",(digest(pending),))
        if not ticket or not user: raise HTTPException(400,"Login request expired")
        c.execute("DELETE FROM tickets WHERE ticket=?",(row["ticket"],))
        code=random_token()
        c.execute("INSERT INTO codes VALUES(?,?,?,?,?,?,?,?,0)",(digest(code),user["sub"],ticket["client"],ticket["redirect"],ticket["challenge"],ticket["nonce"],ticket["scope"],now+120))
        c.execute("INSERT INTO audit VALUES(?,?,?,?,?)",(str(uuid.uuid4()),user["sub"],"LOGIN","SUCCESS_MFA",now))
        c.commit()
    return RedirectResponse(ticket["redirect"]+"?"+urlencode({"code":code,"state":ticket["state"]}),status_code=303)

@app.post("/token")
async def token(request:Request,response:Response):
    response.headers["Cache-Control"]="no-store"
    response.headers["Pragma"]="no-cache"
    d=await read_bounded_form(request); get=lambda k:(d.get(k) or [""])[0]
    client=get("client_id"); grant=get("grant_type"); now=int(time.time())
    if grant=="client_credentials":
        auth=request.headers.get("authorization","")
        if not auth.startswith("Basic "): raise HTTPException(401,"client authentication required")
        try:
            decoded=base64.b64decode(auth[6:],validate=True).decode("utf-8")
            machine_id,secret=decoded.split(":",1)
        except Exception as exc: raise HTTPException(401,"invalid_client") from exc
        with connect() as c:
            machine=c.execute("SELECT * FROM oidc_clients WHERE client_id=? AND active=1",(machine_id,)).fetchone()
            if not machine or not check_password(secret,machine["secret_hash"]): raise HTTPException(401,"invalid_client")
            scope=get("scope") or "xroad.service"
            if scope!="xroad.service": raise HTTPException(400,"invalid_scope")
            machine_claims=json.loads(machine["claims"]); machine_roles=json.loads(machine["roles"])
            jti=str(uuid.uuid4())
            access=sign({**machine_claims,"iss":ISSUER,"sub":"service:"+machine_id,"client_id":machine_id,"iat":now,"nbf":now-2,"exp":now+TTL,"jti":jti,"aud":AUDIENCE,"scope":scope,"roles":machine_roles})
            c.execute("INSERT INTO access_sessions VALUES(?,?,?,?,0)",(jti,"service:"+machine_id,machine_id,now+TTL))
        return {"access_token":access,"token_type":"Bearer","expires_in":TTL,"scope":scope}
    if client!=CLIENT_ID: raise HTTPException(400,"invalid_client")
    with connect() as c:
        # Serialize one-time credential consumption so concurrent requests cannot
        # both redeem the same authorization code or refresh token.
        if grant in {"authorization_code","refresh_token"}:
            c.execute("BEGIN IMMEDIATE")
        if grant=="authorization_code":
            code=get("code"); verifier=get("code_verifier")
            row=c.execute("SELECT * FROM codes WHERE code=?",(digest(code),)).fetchone()
            if not row or row["used"] or row["expires"]<now or row["client"]!=client or row["redirect"]!=get("redirect_uri"): raise HTTPException(400,"invalid_grant")
            if not re.fullmatch(r"[A-Za-z0-9._~-]{43,128}",verifier) or not secrets.compare_digest(b64u(hashlib.sha256(verifier.encode()).digest()),row["challenge"]): raise HTTPException(400,"invalid_grant")
            consumed=c.execute("UPDATE codes SET used=1 WHERE code=? AND used=0 AND expires>=?",(digest(code),now)).rowcount
            if consumed!=1: raise HTTPException(400,"invalid_grant")
            user=c.execute("SELECT * FROM users WHERE sub=? AND active=1",(row["sub"],)).fetchone()
            if not user: raise HTTPException(400,"invalid_grant")
            scope=row["scope"]; nonce=row["nonce"]
        elif grant=="refresh_token":
            old=c.execute("SELECT * FROM refresh WHERE token=?",(digest(get("refresh_token")),)).fetchone()
            if not old or old["used"] or old["expires"]<now or old["client"]!=client: raise HTTPException(400,"invalid_grant")
            consumed=c.execute("UPDATE refresh SET used=1 WHERE token=? AND used=0 AND expires>=? AND client=?",(digest(get("refresh_token")),now,client)).rowcount
            if consumed!=1: raise HTTPException(400,"invalid_grant")
            user=c.execute("SELECT * FROM users WHERE sub=? AND active=1",(old["sub"],)).fetchone()
            if not user: raise HTTPException(400,"invalid_grant")
            scope=old["scope"]; nonce=None
        else: raise HTTPException(400,"unsupported_grant_type")
        claims=json.loads(user["claims"]); roles=json.loads(user["roles"])
        jti=str(uuid.uuid4())
        access=sign({**claims,"name":user["name"],"preferred_username":user["username"],"iss":ISSUER,"sub":user["sub"],"iat":now,"nbf":now-2,"exp":now+TTL,"jti":jti,"aud":AUDIENCE,"scope":scope,"roles":roles})
        c.execute("INSERT INTO access_sessions VALUES(?,?,?,?,0)",(jti,user["sub"],client,now+TTL))
        idc={"iss":ISSUER,"sub":user["sub"],"aud":CLIENT_ID,"iat":now,"exp":now+TTL,"name":user["name"],"preferred_username":user["username"]}
        if nonce: idc["nonce"]=nonce
        ident=sign(idc); refresh=random_token()
        c.execute("INSERT INTO refresh VALUES(?,?,?,?,?,0)",(digest(refresh),user["sub"],client,scope,now+28800))
        if grant in {"authorization_code","refresh_token"}:
            c.commit()
    return {"access_token":access,"token_type":"Bearer","expires_in":TTL,"id_token":ident,"refresh_token":refresh,"scope":scope}

@app.get("/userinfo")
def userinfo(request:Request):
    auth=request.headers.get("authorization","")
    if not auth.startswith("Bearer "): raise HTTPException(401,"Bearer token required")
    try:
        raw=auth[7:]
        header=jwt.get_unverified_header(raw)
        key=SIGNING_PUBLIC_KEYS.get(header.get("kid"))
        if key is None: raise jwt.InvalidTokenError("Unknown signing key")
        c=jwt.decode(raw,key,algorithms=["RS256"],issuer=ISSUER,audience=AUDIENCE)
    except jwt.PyJWTError: raise HTTPException(401,"Invalid access token")
    with connect() as db:
        session=db.execute("SELECT 1 FROM access_sessions WHERE jti=? AND sub=? AND expires>=? AND revoked=0",(c.get("jti"),c.get("sub"),int(time.time()))).fetchone()
        if not session: raise HTTPException(401,"Inactive access token")
    return {"sub":c["sub"],"roles":c.get("roles",[]),"name":c.get("name"),"preferred_username":c.get("preferred_username")}


async def read_bounded_form(request:Request):
    content_type=request.headers.get("content-type","").split(";",1)[0].strip().lower()
    if content_type!="application/x-www-form-urlencoded":
        raise HTTPException(415,"application/x-www-form-urlencoded is required")
    body=bytearray()
    async for chunk in request.stream():
        if len(body)+len(chunk)>65536:
            raise HTTPException(413,"Request body exceeds the 64 KiB limit")
        body.extend(chunk)
    try:
        return parse_qs(body.decode("utf-8"),max_num_fields=64)
    except UnicodeDecodeError as exc:
        raise HTTPException(400,"Request body must be UTF-8 form data") from exc
    except ValueError as exc:
        raise HTTPException(400,"Form contains too many fields.") from exc


def authenticate_oauth_client(request:Request):
    auth=request.headers.get("authorization","")
    if not auth.startswith("Basic "): raise HTTPException(401,"client authentication required",headers={"WWW-Authenticate":"Basic"})
    try:
        decoded=base64.b64decode(auth[6:],validate=True).decode("utf-8")
        client_id,secret=decoded.split(":",1)
    except Exception as exc: raise HTTPException(401,"invalid_client") from exc
    with connect() as c:
        client=c.execute("SELECT * FROM oidc_clients WHERE client_id=? AND active=1",(client_id,)).fetchone()
        if not client or not check_password(secret,client["secret_hash"]): raise HTTPException(401,"invalid_client")
    return client_id


@app.post("/introspect")
async def introspect(request:Request):
    client_id=authenticate_oauth_client(request)
    d=await read_bounded_form(request); raw=(d.get("token") or [""])[0]
    if not raw: raise HTTPException(400,"token is required")
    try:
        header=jwt.get_unverified_header(raw)
        key=SIGNING_PUBLIC_KEYS.get(header.get("kid"))
        if key is None: raise jwt.InvalidTokenError("Unknown signing key")
        claims=jwt.decode(raw,key,algorithms=["RS256"],issuer=ISSUER,audience=AUDIENCE)
    except jwt.PyJWTError:
        return JSONResponse({"active":False},headers={"Cache-Control":"no-store"})
    with connect() as c:
        session=c.execute("SELECT * FROM access_sessions WHERE jti=? AND sub=? AND client=? AND expires>=? AND revoked=0",(claims.get("jti"),claims.get("sub"),claims.get("client_id",CLIENT_ID),int(time.time()))).fetchone()
        if not session: return JSONResponse({"active":False},headers={"Cache-Control":"no-store"})
        if claims.get("sub","").startswith("service:"):
            registered=c.execute("SELECT active FROM oidc_clients WHERE client_id=?",(claims.get("client_id"),)).fetchone()
            if not registered or not registered["active"]: return JSONResponse({"active":False},headers={"Cache-Control":"no-store"})
        else:
            user=c.execute("SELECT active FROM users WHERE sub=?",(claims.get("sub"),)).fetchone()
            if not user or not user["active"]: return JSONResponse({"active":False},headers={"Cache-Control":"no-store"})
    return JSONResponse({"active":True,"sub":claims["sub"],"client_id":claims.get("client_id",CLIENT_ID),"scope":claims.get("scope",""),"roles":claims.get("roles",[]),"exp":claims["exp"],"iat":claims["iat"],"iss":claims["iss"],"aud":claims["aud"]},headers={"Cache-Control":"no-store"})


@app.post("/revoke")
async def revoke(request:Request):
    d=await read_bounded_form(request)
    auth=request.headers.get("authorization","")
    if auth.startswith("Basic "):
        client_id=authenticate_oauth_client(request)
    else:
        # The first-party browser client is public and cannot safely hold a secret.
        # Its client_id scopes revocation to its own tokens, as permitted for public clients.
        client_id=(d.get("client_id") or [""])[0]
        if client_id!=CLIENT_ID:
            raise HTTPException(401,"invalid_client")
    raw=(d.get("token") or [""])[0]
    if not raw: return Response(status_code=200)
    with connect() as c:
        refresh=c.execute("SELECT * FROM refresh WHERE token=? AND client=?",(digest(raw),client_id)).fetchone()
        if refresh:
            c.execute("UPDATE refresh SET used=1 WHERE token=? AND client=?",(digest(raw),client_id))
            return Response(status_code=200)
        try:
            header=jwt.get_unverified_header(raw)
            key=SIGNING_PUBLIC_KEYS.get(header.get("kid"))
            if key is None: raise jwt.InvalidTokenError("Unknown signing key")
            claims=jwt.decode(raw,key,algorithms=["RS256"],issuer=ISSUER,audience=AUDIENCE,options={"verify_exp":False})
        except jwt.PyJWTError:
            return Response(status_code=200)
        c.execute("UPDATE access_sessions SET revoked=1 WHERE jti=? AND client=?",(claims.get("jti"),client_id))
    return Response(status_code=200)
