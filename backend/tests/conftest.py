from __future__ import annotations

from datetime import timedelta

import pytest
from api_fixtures import NOW, FakeCassandra, FakeCluster, seed
from app.main import create_app
from app.state import AppResources
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.pool import StaticPool

from mobility_common.db.schema import metadata


@pytest.fixture
def engine():
    eng = create_engine(
        "sqlite+pysqlite://", poolclass=StaticPool, connect_args={"check_same_thread": False}
    )
    metadata.create_all(eng)
    yield eng
    eng.dispose()


@pytest.fixture
def empty_engine():
    eng = create_engine(
        "sqlite+pysqlite://", poolclass=StaticPool, connect_args={"check_same_thread": False}
    )
    metadata.create_all(eng)
    yield eng
    eng.dispose()


@pytest.fixture
def seeded_engine(engine):
    seed(engine, at=NOW - timedelta(hours=2), run_id="run-old")
    seed(engine)
    return engine


@pytest.fixture
def make_client():
    clients = []

    def factory(engine, cassandra=None, cluster=None):
        resources = AppResources(
            engine=engine, cassandra_session=cassandra, cassandra_cluster=cluster
        )
        client = TestClient(create_app(resources))
        client.__enter__()
        clients.append(client)
        return client

    yield factory
    for c in clients:
        c.__exit__(None, None, None)


@pytest.fixture
def client(seeded_engine, make_client):
    return make_client(seeded_engine, FakeCassandra(), FakeCluster())
