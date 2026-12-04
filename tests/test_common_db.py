import pytest
from sqlalchemy import inspect

from mobility_common.db import cassandra as cass
from mobility_common.db.postgres import ensure_schema, make_engine
from mobility_common.settings import CassandraSettings, PostgresSettings


def test_postgres_url_is_built_and_password_escaped(monkeypatch):
    monkeypatch.setenv("POSTGRES_HOST", "db")
    monkeypatch.setenv("POSTGRES_PASSWORD", "p@ss:word/1")
    monkeypatch.delenv("DATABASE_URL", raising=False)
    settings = PostgresSettings()
    assert settings.url == "postgresql+psycopg://mobility:p%40ss%3Aword%2F1@db:5432/mobility"


def test_database_url_override(monkeypatch):
    monkeypatch.setenv("DATABASE_URL", "sqlite+pysqlite://")
    assert PostgresSettings().url == "sqlite+pysqlite://"


def test_make_engine_and_schema_on_sqlite(monkeypatch):
    monkeypatch.setenv("DATABASE_URL", "sqlite+pysqlite://")
    engine = make_engine(PostgresSettings())
    ensure_schema(engine)
    ensure_schema(engine)  # idempotent
    tables = set(inspect(engine).get_table_names())
    assert {
        "vehicles_current",
        "vehicle_types",
        "ingestion_runs",
        "weather_observations",
        "fleet_stats_snapshots",
    } <= tables


def test_make_engine_postgres_pool_options():
    engine = make_engine(PostgresSettings(host="h", password="x"))
    assert engine.pool.size() == 5
    engine.dispose()


def test_cassandra_settings_hosts(monkeypatch):
    monkeypatch.setenv("CASSANDRA_CONTACT_POINTS", "c-0.svc, c-1.svc ,,c-2.svc")
    monkeypatch.setenv("CASSANDRA_REPLICATION_FACTOR", "3")
    settings = CassandraSettings()
    assert settings.hosts == ["c-0.svc", "c-1.svc", "c-2.svc"]
    assert settings.replication_factor == 3


def test_schema_statements_use_network_topology_rf():
    statements = cass.schema_statements("mobility", "dc1", 3)
    assert "'class': 'NetworkTopologyStrategy', 'dc1': 3" in statements[0]
    assert any(
        "vehicle_history" in s and "PRIMARY KEY ((vehicle_id), ingested_at)" in s
        for s in statements
    )
    assert any("fleet_stats_by_day" in s for s in statements)
    assert any("consistency_probe" in s for s in statements)


@pytest.mark.parametrize("bad", ["mobility;DROP", "1abc", "a-b", ""])
def test_schema_statements_reject_injection(bad):
    with pytest.raises(ValueError):
        cass.schema_statements(bad, "dc1", 3)


def test_ensure_schema_executes_all_statements():
    executed = []

    class Session:
        def execute(self, statement):
            executed.append(statement)

    cass.ensure_schema(Session(), CassandraSettings(keyspace="ks1", datacenter="dc1"))
    assert "CREATE KEYSPACE IF NOT EXISTS ks1" in executed[0]
    assert len(executed) == 4


def test_consistency_level_mapping():
    from cassandra import ConsistencyLevel

    assert cass.consistency_level("quorum") == ConsistencyLevel.QUORUM
    assert cass.consistency_level("ALL") == ConsistencyLevel.ALL
    with pytest.raises(ValueError):
        cass.consistency_level("TWO_AND_A_HALF")
