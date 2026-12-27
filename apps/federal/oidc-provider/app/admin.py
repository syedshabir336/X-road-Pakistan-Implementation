"""Offline administrator commands; run inside the OIDC provider container."""
import argparse
import getpass
import json
import secrets
import sys
import time
import uuid

from . import main as oidc
from . import mfa


def main():
    parser=argparse.ArgumentParser(description="Manage local Pakistan X-Road OIDC accounts")
    sub=parser.add_subparsers(dest="command",required=True)
    user=sub.add_parser("create-user");user.add_argument("--username",required=True);user.add_argument("--display-name",required=True);user.add_argument("--roles",nargs="+",required=True);user.add_argument("--claims",default="{}")
    disable_user=sub.add_parser("disable-user");disable_user.add_argument("--username",required=True)
    reset_password=sub.add_parser("reset-password",help="Reset a user's password and revoke active sessions and outstanding credentials")
    reset_password.add_argument("--username",required=True)
    revoke_sessions=sub.add_parser("revoke-sessions",help="Immediately revoke all sessions and outstanding credentials for a user")
    revoke_sessions.add_argument("--username",required=True)
    client=sub.add_parser("create-client");client.add_argument("--client-id",required=True);client.add_argument("--roles",nargs="+",required=True);client.add_argument("--claims",default="{}")
    disable_client=sub.add_parser("disable-client");disable_client.add_argument("--client-id",required=True)
    enroll=sub.add_parser("mfa-enroll",help="Start administrator-controlled TOTP enrollment")
    enroll.add_argument("--username",required=True)
    confirm=sub.add_parser("mfa-confirm",help="Confirm TOTP enrollment and issue recovery codes")
    confirm.add_argument("--username",required=True)
    disable_mfa=sub.add_parser("mfa-disable",help="Disable MFA for an account after verified offline recovery")
    disable_mfa.add_argument("--username",required=True)
    rotate=sub.add_parser("rotate-signing-key");rotate.add_argument("--archive-dir",default="/data/keys")
    args=parser.parse_args()
    oidc.initialize()
    if args.command=="create-user":
        password=getpass.getpass("New account password (12+ characters): ")
        if len(password)<12: parser.error("Password must contain at least 12 characters.")
        try: claims=json.loads(args.claims)
        except json.JSONDecodeError: parser.error("--claims must be valid JSON.")
        reserved={"iss","sub","aud","exp","iat","nbf","jti","scope","roles"}
        if not isinstance(claims,dict) or reserved.intersection(claims): parser.error("Claims must be an object without reserved JWT claims.")
        with oidc.connect() as c:
            if c.execute("SELECT 1 FROM users WHERE username=?",(args.username,)).fetchone(): parser.error("Username already exists.")
            c.execute("INSERT INTO users VALUES(?,?,?,?,?,?,1)",(str(uuid.uuid4()),args.username,args.display_name,oidc.hash_password(password),json.dumps(sorted(set(args.roles))),json.dumps(claims)))
        oidc.audit("local-admin","USER_CREATED","SUCCESS")
        print("User created.")
    elif args.command=="disable-user":
        with oidc.connect() as c:
            user=c.execute("SELECT sub FROM users WHERE username=?",(args.username,)).fetchone()
            result=c.execute("UPDATE users SET active=0 WHERE username=?",(args.username,))
            if user:
                c.execute("DELETE FROM refresh WHERE sub=?",(user["sub"],))
                c.execute("DELETE FROM codes WHERE sub=?",(user["sub"],))
                c.execute("DELETE FROM mfa_pending WHERE sub=?",(user["sub"],))
                c.execute("UPDATE access_sessions SET revoked=1 WHERE sub=?",(user["sub"],))
        if not result.rowcount: parser.error("User not found.")
        oidc.audit(user["sub"],"USER_DISABLED","SUCCESS")
        print("User disabled.")
    elif args.command=="revoke-sessions":
        with oidc.connect() as c:
            user=c.execute("SELECT sub FROM users WHERE username=?",(args.username,)).fetchone()
            if not user: parser.error("User not found.")
            c.execute("UPDATE access_sessions SET revoked=1 WHERE sub=?",(user["sub"],))
            c.execute("UPDATE refresh SET used=1 WHERE sub=?",(user["sub"],))
            c.execute("DELETE FROM codes WHERE sub=?",(user["sub"],))
            c.execute("DELETE FROM mfa_pending WHERE sub=?",(user["sub"],))
        oidc.audit(user["sub"],"ALL_SESSIONS_REVOKED_BY_ADMIN","SUCCESS")
        print("All access sessions, refresh credentials, unused authorization codes and pending MFA challenges have been revoked.")
    elif args.command=="reset-password":
        password=getpass.getpass("New account password (14+ characters): ")
        confirmation=getpass.getpass("Confirm new password: ")
        if len(password)<14: parser.error("Password must contain at least 14 characters.")
        if not secrets.compare_digest(password,confirmation): parser.error("Password confirmation does not match.")
        with oidc.connect() as c:
            user=c.execute("SELECT sub FROM users WHERE username=? AND active=1",(args.username,)).fetchone()
            if not user: parser.error("Active user not found.")
            c.execute("UPDATE users SET password=? WHERE sub=?",(oidc.hash_password(password),user["sub"]))
            c.execute("DELETE FROM refresh WHERE sub=?",(user["sub"],))
            c.execute("DELETE FROM codes WHERE sub=?",(user["sub"],))
            c.execute("DELETE FROM mfa_pending WHERE sub=?",(user["sub"],))
            c.execute("UPDATE access_sessions SET revoked=1 WHERE sub=?",(user["sub"],))
        oidc.audit(user["sub"],"PASSWORD_RESET_BY_ADMIN","SUCCESS")
        print("Password reset. Existing access sessions, refresh credentials, authorization codes, and pending MFA challenges were revoked.")
    elif args.command=="create-client":
        try: claims=json.loads(args.claims)
        except json.JSONDecodeError: parser.error("--claims must be valid JSON.")
        reserved={"iss","sub","aud","exp","iat","nbf","jti","scope","roles","client_id"}
        if not isinstance(claims,dict) or reserved.intersection(claims): parser.error("Claims must be an object without reserved JWT claims.")
        secret=secrets.token_urlsafe(48)
        with oidc.connect() as c:
            if c.execute("SELECT 1 FROM oidc_clients WHERE client_id=?",(args.client_id,)).fetchone(): parser.error("Client ID already exists.")
            c.execute("INSERT INTO oidc_clients VALUES(?,?,?,?,1)",(args.client_id,oidc.hash_password(secret),json.dumps(sorted(set(args.roles))),json.dumps(claims)))
        oidc.audit("local-admin","CLIENT_CREATED","SUCCESS")
        print("Client created. Store this secret securely; it will not be shown again:")
        print(secret)
    elif args.command=="disable-client":
        with oidc.connect() as c:
            result=c.execute("UPDATE oidc_clients SET active=0 WHERE client_id=?",(args.client_id,))
            c.execute("UPDATE access_sessions SET revoked=1 WHERE client=?",(args.client_id,))
            c.execute("UPDATE refresh SET used=1 WHERE client=?",(args.client_id,))
        if not result.rowcount: parser.error("Client not found.")
        oidc.audit("local-admin","CLIENT_DISABLED","SUCCESS")
        print("Client disabled.")
    elif args.command=="mfa-enroll":
        with oidc.connect() as c:
            user=c.execute("SELECT * FROM users WHERE username=? AND active=1",(args.username,)).fetchone()
            if not user: parser.error("Active user not found.")
            existing=c.execute("SELECT * FROM mfa_state WHERE sub=?",(user["sub"],)).fetchone()
            if existing and existing["enabled"]: parser.error("MFA is already enabled; use the documented recovery process before re-enrollment.")
            secret=mfa.new_secret()
            envelope=mfa.encrypt_secret(secret)
            c.execute("INSERT INTO mfa_state(sub,secret,enabled,last_counter) VALUES(?,?,0,-1) ON CONFLICT(sub) DO UPDATE SET secret=excluded.secret,enabled=0,last_counter=-1",(user["sub"],envelope))
            c.execute("DELETE FROM mfa_recovery WHERE sub=?",(user["sub"],))
        oidc.audit(user["sub"],"MFA_ENROLLMENT_STARTED","SUCCESS")
        print("Provision this URI in the user's authenticator app:")
        print(mfa.provisioning_uri(secret,args.username))
        print("Manual secret (handle as a credential): "+secret)
        print("Enrollment is not active until mfa-confirm succeeds.")
    elif args.command=="mfa-confirm":
        with oidc.connect() as c:
            user=c.execute("SELECT * FROM users WHERE username=? AND active=1",(args.username,)).fetchone()
            if not user: parser.error("Active user not found.")
            state=c.execute("SELECT * FROM mfa_state WHERE sub=? AND enabled=0",(user["sub"],)).fetchone()
            if not state: parser.error("No pending MFA enrollment exists.")
            secret=mfa.decrypt_secret(state["secret"])
            code=getpass.getpass("Current six-digit authenticator code: ").strip()
            counter=mfa.verify_totp(secret,code)
            if counter is None: parser.error("Authenticator code did not verify; enrollment remains pending.")
            codes,hashes=mfa.new_recovery_codes()
            c.execute("DELETE FROM mfa_recovery WHERE sub=?",(user["sub"],))
            c.executemany("INSERT INTO mfa_recovery(sub,code_hash) VALUES(?,?)",[(user["sub"],value) for value in hashes])
            c.execute("UPDATE mfa_state SET enabled=1,last_counter=? WHERE sub=?",(counter,user["sub"]))
        oidc.audit(user["sub"],"MFA_ENROLLED","SUCCESS")
        print("MFA enabled. Store these one-time recovery codes securely; they are shown only once:")
        for value in codes: print(value)
    elif args.command=="mfa-disable":
        with oidc.connect() as c:
            user=c.execute("SELECT * FROM users WHERE username=?",(args.username,)).fetchone()
            if not user: parser.error("User not found.")
            c.execute("DELETE FROM mfa_pending WHERE sub=?",(user["sub"],))
            c.execute("DELETE FROM mfa_recovery WHERE sub=?",(user["sub"],))
            c.execute("DELETE FROM mfa_state WHERE sub=?",(user["sub"],))
            c.execute("UPDATE access_sessions SET revoked=1 WHERE sub=?",(user["sub"],))
            c.execute("UPDATE refresh SET used=1 WHERE sub=?",(user["sub"],))
            c.execute("DELETE FROM codes WHERE sub=?",(user["sub"],))
        oidc.audit(user["sub"],"MFA_DISABLED_BY_ADMIN","SUCCESS")
        print("MFA disabled; existing sessions and credentials were revoked. For privileged roles, subsequent login remains blocked until MFA is re-enrolled.")
    elif args.command=="rotate-signing-key":
        archive,new_kid=oidc.rotate_signing_key(args.archive_dir)
        oidc.audit("local-admin","SIGNING_KEY_ROTATED","SUCCESS")
        print("New active signing key ID: "+new_kid)
        print("Previous public key archived at: "+archive)
        print("Add this path to OIDC_PREVIOUS_SIGNING_KEYS, preserving any existing entries:")
        print(archive)
        print("Restart the provider and verify that JWKS publishes both key IDs before retiring the previous public key after all old access/ID tokens have expired and verifier caches have refreshed.")

if __name__=="__main__":
    main()
