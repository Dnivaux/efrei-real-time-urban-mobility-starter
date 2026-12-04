"""Reconnexion paresseuse à Cassandra quand l'API démarre avant le cluster."""

from api_fixtures import FakeCassandra, FakeCluster
from app.main import create_app
from app.state import AppResources
from fastapi.testclient import TestClient


class Clock:
    def __init__(self):
        self.now = 0.0

    def __call__(self):
        return self.now


def make_resources(engine, connector, clock):
    return AppResources(
        engine=engine,
        cassandra_connector=connector,
        reconnect_interval_seconds=30,
        clock=clock,
    )


def test_ensure_cassandra_is_rate_limited_then_connects(seeded_engine):
    clock = Clock()
    calls = {"n": 0}
    cluster, session = FakeCluster(), FakeCassandra()

    def connector():
        calls["n"] += 1
        if calls["n"] == 1:
            raise ConnectionError("NoHostAvailable")
        return cluster, session

    res = make_resources(seeded_engine, connector, clock)
    assert res.cassandra_expected
    assert res.ensure_cassandra() is False  # 1re tentative : échec
    clock.now = 10
    assert res.ensure_cassandra() is False  # trop tôt : pas de nouvelle tentative
    assert calls["n"] == 1
    clock.now = 31
    assert res.ensure_cassandra() is True
    assert res.cassandra_session is session and res.cassandra_cluster is cluster
    assert res.ensure_cassandra() is True  # déjà connecté : aucun nouvel appel
    assert calls["n"] == 2


def test_readiness_reports_cassandra_down_then_up(seeded_engine):
    clock = Clock()
    state = {"ready": False}

    def connector():
        if not state["ready"]:
            raise ConnectionError("NoHostAvailable")
        return FakeCluster(), FakeCassandra()

    res = make_resources(seeded_engine, connector, clock)
    with TestClient(create_app(res)) as client:
        body = client.get("/api/health/ready").json()
        assert body["status"] == "degraded" and body["checks"]["cassandra"] == "down"
        # L'historique est servi par PostgreSQL en attendant
        assert client.get("/api/history/fleet?hours=24").json()["source"] == "postgres"

        state["ready"] = True
        clock.now = 60
        body = client.get("/api/health/ready").json()
        assert body["status"] == "ok" and body["checks"]["cassandra"].startswith("up (3/3")
        assert client.get("/api/history/fleet?hours=24").json()["source"] == "cassandra"


def test_resources_without_cassandra_are_disabled(seeded_engine):
    res = AppResources(engine=seeded_engine)
    assert not res.cassandra_expected
    assert res.ensure_cassandra() is False
