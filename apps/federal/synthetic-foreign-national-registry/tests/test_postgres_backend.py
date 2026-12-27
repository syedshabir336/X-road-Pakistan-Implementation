"""PostgreSQL-only integration check for the foreign registry."""
import os
import pytest
from app import foreign_registry_main as api


@pytest.mark.skipif(
    not os.getenv("FOREIGN_REGISTRY_POSTGRES_TEST_URL"),
    reason="Set FOREIGN_REGISTRY_POSTGRES_TEST_URL to run the PostgreSQL integration test.",
)
def test_postgres_connection_and_conflict_handling():
    api.DATABASE_URL = os.environ["FOREIGN_REGISTRY_POSTGRES_TEST_URL"]
    with api.connect() as db:
        db.execute("CREATE TEMP TABLE registry_adapter_test (key TEXT PRIMARY KEY, value TEXT NOT NULL) ON COMMIT DROP")
        db.execute("INSERT INTO registry_adapter_test VALUES(%s, %s) ON CONFLICT DO NOTHING", ("one", "first"))
        db.execute("INSERT INTO registry_adapter_test VALUES(%s, %s) ON CONFLICT DO NOTHING", ("one", "duplicate"))
        row = db.execute("SELECT value FROM registry_adapter_test WHERE key=%s", ("one",)).fetchone()
        assert row["value"] == "first"
