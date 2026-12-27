"""Offline administrator commands; run inside the OIDC provider container."""
import argparse
import getpass
import json
import secrets
import sys
import time
import uuid

from . import main as oidc


def main():
    parser=argparse.ArgumentParser(description="Manage local Pakistan X-Road OIDC accounts")
    sub=parser.add_subparsers(dest="command",required=True)
    user=sub.add_parser("create-user");user.add_argument("--username",required=True);user.add_argument("--display-name",required=True);user.add_argument("--roles",nargs="+",required=True);user.add_argument("--claims",default="{}")
    disable_user=sub.add_parser("disable-user");disable_user.add_argument("--username",required=True)
    client=sub.add_parser("create-client");client.add_argument("--client-id",required=True);client.add_argument("--roles",nargs="+",required=True);client.add_argument("--claims",default="{}")
    disable_client=sub.add_parser("disable-client");disable_client.add_argument("--client-id",required=True)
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
            result=c.execute("UPDATE users SET active=0 WHERE username=?",(args.username,))
        if not result.rowcount: parser.error("User not found.")
        oidc.audit("local-admin","USER_DISABLED","SUCCESS")
        print("User disabled.")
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
        if not result.rowcount: parser.error("Client not found.")
        oidc.audit("local-admin","CLIENT_DISABLED","SUCCESS")
        print("Client disabled.")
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
