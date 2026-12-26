from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, inspect


def test_business_registry_migrations_upgrade_and_downgrade(tmp_path, monkeypatch):
    database_url = f"sqlite:///{tmp_path / 'business_registry.db'}"
    monkeypatch.setenv("BUSINESS_REGISTRY_DATABASE_URL", database_url)
    config = Config("alembic.ini")
    command.upgrade(config, "head")
    engine = create_engine(database_url)
    try:
        tables = set(inspect(engine).get_table_names())
        assert {
            "alembic_version",
            "business_registry_businesses",
            "business_registry_owners",
            "business_registry_events",
            "business_registry_filings",
            "business_registry_ownership_changes",
            "business_registry_registrar_credentials",
            "business_registry_credential_audit_events",
        }.issubset(tables)
    finally:
        engine.dispose()
    command.downgrade(config, "base")
    engine = create_engine(database_url)
    try:
        tables = set(inspect(engine).get_table_names())
        assert "business_registry_businesses" not in tables
        assert "business_registry_registrar_credentials" not in tables
    finally:
        engine.dispose()
