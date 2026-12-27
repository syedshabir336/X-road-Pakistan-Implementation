import json
import sys

from app import admin, main as oidc


def test_admin_password_reset_revokes_refresh_codes_and_pending_mfa(tmp_path, monkeypatch):
    monkeypatch.setattr(oidc, "DB", str(tmp_path / "oidc.db"))
    monkeypatch.setattr(oidc, "KEY", str(tmp_path / "signing.pem"))
    monkeypatch.setenv("OIDC_BOOTSTRAP_USERS", '[{"username":"recovery.user","password":"old-password-value","display_name":"Recovery User","roles":["PATIENT"],"claims":{}}]')
    monkeypatch.setenv("OIDC_CONFIDENTIAL_CLIENTS", "")
    oidc.initialize()
    with oidc.connect() as db:
        user = db.execute("SELECT sub,password FROM users WHERE username='recovery.user'").fetchone()
        db.execute("INSERT INTO refresh VALUES(?,?,?,?,?,0)", (oidc.digest("refresh-value"),user["sub"],"sehat-portal","openid",9999999999))
        db.execute("INSERT INTO codes VALUES(?,?,?,?,?,?,?,?,0)", (oidc.digest("code-value"),user["sub"],"sehat-portal","http://localhost/callback","challenge","nonce","openid",9999999999))
        db.execute("INSERT INTO mfa_pending VALUES(?,?,?,?,0)", (oidc.digest("pending-value"),"ticket-hash",user["sub"],9999999999))
    monkeypatch.setattr(sys, "argv", ["app.admin","reset-password","--username","recovery.user"])
    answers = iter(["new-password-that-is-long-enough", "new-password-that-is-long-enough"])
    monkeypatch.setattr(admin.getpass, "getpass", lambda prompt: next(answers))

    admin.main()

    with oidc.connect() as db:
        updated = db.execute("SELECT password FROM users WHERE sub=?",(user["sub"],)).fetchone()
        assert oidc.check_password("new-password-that-is-long-enough",updated["password"])
        assert not db.execute("SELECT 1 FROM refresh WHERE sub=?",(user["sub"],)).fetchone()
        assert not db.execute("SELECT 1 FROM codes WHERE sub=?",(user["sub"],)).fetchone()
        assert not db.execute("SELECT 1 FROM mfa_pending WHERE sub=?",(user["sub"],)).fetchone()
