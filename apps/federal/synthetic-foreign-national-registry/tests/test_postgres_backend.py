"""Optional PostgreSQL integration smoke test for the registry DB adapter."""
import os
import pytest
from app import foreign_registry_main as api


@pytest.mark.skipif(
    not os.getenv("FOREIGN_REGISTRY_POSTGRES_TEST_URL"),
    reason="Set FOREIGN_REGISTRY_POSTGRES_TEST_URL to run the PostgreSQL integration test.",
)
def test_postgres_connection_and_sqlite_compatibility(monkeypatch):
    monkeypatch.setattr(api, "DATABASE_URL", os.environ["FOREIGN_REGISTRY_POSTGRES_TEST_URL"])
    with api.connect() as db:
        db.execute(
            "CREATE TEMP TABLE registry_adapter_test (key TEXT PRIMARY KEY, value TEXT NOT NULL) ON COMMIT DROP"
        )
        db.execute("INSERT OR IGNORE INTO registry_adapter_test VALUES(?, ?)", ("one", "first"))
        db.execute("INSERT OR IGNORE INTO registry_adapter_test VALUES(?, ?)", ("one", "duplicate"))
        row = db.execute("SELECT value FROM registry_adapter_test WHERE key=?", ("one",)).fetchone()
        assert row["value"] == "first"
