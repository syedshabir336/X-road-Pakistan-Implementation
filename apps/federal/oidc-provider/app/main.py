"""OIDC provider."""
import os, sqlite3, json, time, uuid, secrets, hashlib, base64
from pathlib import Path
from contextlib import asynccontextmanager, contextmanager
from urllib.parse import parse_qs, urlencode
import jwt
from fastapi import FastAPI, Request, HTTPException
from fastapi.responses import HTMLResponse, RedirectResponse, JSONResponse
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa

DB=os.getenv("OIDC_DATABASE","/data/oidc.db")
KEY=os.getenv("OIDC_SIGNING_KEY","/data/signing-key.pem")
ISSUER=os.getenv("OIDC_ISSUER","http://localhost:8088/oidc").rstrip("/")
CLIENT_ID=os.getenv("OIDC_CLIENT_ID","sehat-portal")
AUDIENCE=os.getenv("OIDC_API_AUDIENCE","pakistan-xroad-apis")
TTL=600
PRIVATE=PUBLIC=KID=None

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
    Path(KEY).parent.mkdir(parents=True,exist_ok=True); p=Path(KEY)
    if p.exists(): PRIVATE=serialization.load_pem_private_key(p.read_bytes(),password=None)
    else:
        PRIVATE=rsa.generate_private_key(public_exponent=65537,key_size=3072)
        p.write_bytes(PRIVATE.private_bytes(serialization.Encoding.PEM,serialization.PrivateFormat.PKCS8,serialization.NoEncryption()))
        os.chmod(p,0o600)
    PUBLIC=PRIVATE.public_key(); n=PUBLIC.public_numbers().n
    KID=hashlib.sha256(n.to_bytes((n.bit_length()+7)//8,"big")).hexdigest()[:24]
    with connect() as c:
        c.executescript("""
        CREATE TABLE IF NOT EXISTS users(sub TEXT PRIMARY KEY,username TEXT UNIQUE NOT NULL,name TEXT NOT NULL,password TEXT NOT NULL,roles TEXT NOT NULL,claims TEXT NOT NULL,active INTEGER NOT NULL DEFAULT 1);
        CREATE TABLE IF NOT EXISTS tickets(ticket TEXT PRIMARY KEY,client TEXT,redirect TEXT,state TEXT,nonce TEXT,challenge TEXT,scope TEXT,expires INTEGER);
        CREATE TABLE IF NOT EXISTS codes(code TEXT PRIMARY KEY,sub TEXT,client TEXT,redirect TEXT,challenge TEXT,nonce TEXT,scope TEXT,expires INTEGER,used INTEGER DEFAULT 0);
        CREATE TABLE IF NOT EXISTS refresh(token TEXT PRIMARY KEY,sub TEXT,client TEXT,scope TEXT,expires INTEGER,used INTEGER DEFAULT 0);
        CREATE TABLE IF NOT EXISTS audit(id TEXT PRIMARY KEY,sub TEXT,action TEXT,outcome TEXT,at INTEGER);
        """)
    raw=os.getenv("OIDC_BOOTSTRAP_USERS","")
    if raw:
        users=json.loads(raw)
        if not isinstance(users,list): raise RuntimeError("OIDC_BOOTSTRAP_USERS must be a JSON array")
        with connect() as c:
            for u in users:
                if not all(isinstance(u.get(k),str) and u[k] for k in ("username","password","display_name")): raise RuntimeError("Invalid bootstrap account")
                if not c.execute("SELECT 1 FROM users WHERE username=?",(u["username"],)).fetchone():
                    c.execute("INSERT INTO users VALUES(?,?,?,?,?,?,1)",(str(uuid.uuid4()),u["username"],u["display_name"],hash_password(u["password"]),json.dumps(u.get("roles",[])),json.dumps(u.get("claims",{}))))

def sign(c): return jwt.encode(c,PRIVATE,algorithm="RS256",headers={"kid":KID})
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
    return {"issuer":ISSUER,"authorization_endpoint":ISSUER+"/authorize","token_endpoint":ISSUER+"/token","userinfo_endpoint":ISSUER+"/userinfo","jwks_uri":ISSUER+"/.well-known/jwks.json","response_types_supported":["code"],"subject_types_supported":["public"],"id_token_signing_alg_values_supported":["RS256"],"scopes_supported":["openid","profile"],"token_endpoint_auth_methods_supported":["none"],"grant_types_supported":["authorization_code","refresh_token"],"code_challenge_methods_supported":["S256"]}

@app.get("/.well-known/jwks.json")
def jwks():
    p=PUBLIC.public_numbers()
    return {"keys":[{"kty":"RSA","use":"sig","alg":"RS256","kid":KID,"n":b64u(p.n.to_bytes((p.n.bit_length()+7)//8,"big")),"e":b64u(p.e.to_bytes((p.e.bit_length()+7)//8,"big"))}]}

@app.get("/authorize")
def authorize(response_type:str,client_id:str,redirect_uri:str,scope:str,state:str,nonce:str,code_challenge:str,code_challenge_method:str):
    allowed=[x.strip() for x in os.getenv("OIDC_REDIRECT_URIS","http://localhost:8088/callback,http://127.0.0.1:8088/callback").split(",")]
    if response_type!="code" or client_id!=CLIENT_ID or redirect_uri not in allowed: raise HTTPException(400,"Unregistered client or redirect URI")
    if "openid" not in scope.split() or code_challenge_method!="S256" or len(code_challenge)<40 or not state or not nonce: raise HTTPException(400,"OIDC scope, state, nonce and S256 PKCE are required")
    t=random_token()
    with connect() as c: c.execute("INSERT INTO tickets VALUES(?,?,?,?,?,?,?,?)",(digest(t),client_id,redirect_uri,state,nonce,code_challenge,scope,int(time.time())+300))
    return HTMLResponse(f"""<!doctype html><meta charset="utf-8"><meta name="viewport" content="width=device-width"><title>Pakistan X-Road sign in</title><h1>Pakistan X-Road</h1><p>Sign in to your prototype account</p><form method="post" action="{ISSUER}/login"><input type="hidden" name="ticket" value="{t}"><label>Username <input name="username" autocomplete="username" required></label><label>Password <input name="password" type="password" autocomplete="current-password" required></label><button>Sign in</button></form>""")

@app.post("/login")
async def login(request:Request):
    d=parse_qs((await request.body()).decode()); get=lambda k:(d.get(k) or [""])[0]
    t=get("ticket"); username=get("username"); password=get("password")
    with connect() as c:
        ticket=c.execute("SELECT * FROM tickets WHERE ticket=? AND expires>=?",(digest(t),int(time.time()))).fetchone()
        if not ticket: raise HTTPException(400,"Login request expired")
        user=c.execute("SELECT * FROM users WHERE username=? AND active=1",(username,)).fetchone()
        if not user or not check_password(password,user["password"]):
            audit(user["sub"] if user else None,"LOGIN","DENIED")
            return HTMLResponse("<h1>Sign-in failed</h1><p>Username or password is incorrect.</p>",status_code=401)
        c.execute("DELETE FROM tickets WHERE ticket=?",(digest(t),))
        code=random_token()
        c.execute("INSERT INTO codes VALUES(?,?,?,?,?,?,?,?,0)",(digest(code),user["sub"],ticket["client"],ticket["redirect"],ticket["challenge"],ticket["nonce"],ticket["scope"],int(time.time())+120))
        audit(user["sub"],"LOGIN","SUCCESS")
    return RedirectResponse(ticket["redirect"]+"?"+urlencode({"code":code,"state":ticket["state"]}),status_code=303)

@app.post("/token")
async def token(request:Request):
    d=parse_qs((await request.body()).decode()); get=lambda k:(d.get(k) or [""])[0]
    client=get("client_id"); grant=get("grant_type"); now=int(time.time())
    if client!=CLIENT_ID: raise HTTPException(400,"invalid_client")
    with connect() as c:
        if grant=="authorization_code":
            code=get("code"); verifier=get("code_verifier")
            row=c.execute("SELECT * FROM codes WHERE code=?",(digest(code),)).fetchone()
            if not row or row["used"] or row["expires"]<now or row["client"]!=client or row["redirect"]!=get("redirect_uri"): raise HTTPException(400,"invalid_grant")
            if not secrets.compare_digest(b64u(hashlib.sha256(verifier.encode()).digest()),row["challenge"]): raise HTTPException(400,"invalid_grant")
            c.execute("UPDATE codes SET used=1 WHERE code=?",(digest(code),))
            user=c.execute("SELECT * FROM users WHERE sub=? AND active=1",(row["sub"],)).fetchone()
            if not user: raise HTTPException(400,"invalid_grant")
            scope=row["scope"]; nonce=row["nonce"]
        elif grant=="refresh_token":
            old=c.execute("SELECT * FROM refresh WHERE token=?",(digest(get("refresh_token")),)).fetchone()
            if not old or old["used"] or old["expires"]<now or old["client"]!=client: raise HTTPException(400,"invalid_grant")
            c.execute("UPDATE refresh SET used=1 WHERE token=?",(digest(get("refresh_token")),))
            user=c.execute("SELECT * FROM users WHERE sub=? AND active=1",(old["sub"],)).fetchone()
            if not user: raise HTTPException(400,"invalid_grant")
            scope=old["scope"]; nonce=None
        else: raise HTTPException(400,"unsupported_grant_type")
        claims=json.loads(user["claims"]); roles=json.loads(user["roles"])
        access=sign({**claims,"iss":ISSUER,"sub":user["sub"],"iat":now,"nbf":now-2,"exp":now+TTL,"jti":str(uuid.uuid4()),"aud":AUDIENCE,"scope":scope,"roles":roles})
        idc={"iss":ISSUER,"sub":user["sub"],"aud":CLIENT_ID,"iat":now,"exp":now+TTL,"name":user["name"],"preferred_username":user["username"]}
        if nonce: idc["nonce"]=nonce
        ident=sign(idc); refresh=random_token()
        c.execute("INSERT INTO refresh VALUES(?,?,?,?,?,0)",(digest(refresh),user["sub"],client,scope,now+28800))
    return {"access_token":access,"token_type":"Bearer","expires_in":TTL,"id_token":ident,"refresh_token":refresh,"scope":scope}

@app.get("/userinfo")
def userinfo(request:Request):
    auth=request.headers.get("authorization","")
    if not auth.startswith("Bearer "): raise HTTPException(401,"Bearer token required")
    try: c=jwt.decode(auth[7:],PUBLIC,algorithms=["RS256"],issuer=ISSUER,audience=AUDIENCE)
    except jwt.PyJWTError: raise HTTPException(401,"Invalid access token")
    return {"sub":c["sub"],"roles":c.get("roles",[]),"name":c.get("name")}

@app.post("/revoke")
async def revoke(request:Request):
    d=parse_qs((await request.body()).decode()); value=(d.get("token") or [""])[0]
    with connect() as c: c.execute("UPDATE refresh SET used=1 WHERE token=?",(digest(value),))
    return JSONResponse({"revoked":True})
