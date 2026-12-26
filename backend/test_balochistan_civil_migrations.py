from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, inspect


def test_initial_migration_upgrades_and_downgrades(tmp_path, monkeypatch):
    database_path = tmp_path / "civil_registry.db"
    database_url = f"sqlite:///{database_path}"
    monkeypatch.setenv("BALOCHISTAN_CIVIL_DATABASE_URL", database_url)

    config = Config("alembic.ini")
    command.upgrade(config, "head")

    engine = create_engine(database_url)
    try:
        tables = set(inspect(engine).get_table_names())
        assert {
            "alembic_version",
            "balochistan_local_government_offices",
            "balochistan_civil_registrations",
            "balochistan_civil_registration_audit",
            "balochistan_civil_users", "balochistan_civil_user_roles",
            "balochistan_civil_api_keys", "balochistan_civil_api_key_roles",
            "balochistan_civil_security_audit", "balochistan_civil_login_throttles",
        }.issubset(tables)
    finally:
        engine.dispose()

    command.downgrade(config, "base")
    engine = create_engine(database_url)
    try:
        tables = set(inspect(engine).get_table_names())
        assert "balochistan_civil_registrations" not in tables
        assert "balochistan_local_government_offices" not in tables
        assert "balochistan_civil_users" not in tables
        assert "balochistan_civil_login_throttles" not in tables
    finally:
        engine.dispose()
