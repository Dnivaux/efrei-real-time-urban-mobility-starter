from api_fixtures import FakeCassandra, FakeCluster
from sqlalchemy import create_engine


def test_liveness(client):
    response = client.get("/api/health")
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "ok" and "version" in body


def test_readiness_ok_with_cassandra(client):
    body = client.get("/api/health/ready").json()
    assert body["status"] == "ok"
    assert body["checks"]["postgres"] == "up"
    assert body["checks"]["cassandra"].startswith("up (3/3")


def test_readiness_degraded_when_cassandra_nodes_down(seeded_engine, make_client):
    client = make_client(seeded_engine, FakeCassandra(), FakeCluster(ups=(False, False, False)))
    body = client.get("/api/health/ready").json()
    assert body["status"] == "degraded" and body["checks"]["cassandra"] == "down"


def test_readiness_ok_when_cassandra_disabled(seeded_engine, make_client):
    body = make_client(seeded_engine).get("/api/health/ready").json()
    assert body["status"] == "ok" and body["checks"]["cassandra"] == "disabled"


def test_readiness_503_when_postgres_down(make_client):
    broken = create_engine("sqlite+pysqlite:////nonexistent/dir/db.sqlite")
    response = make_client(broken).get("/api/health/ready")
    assert response.status_code == 503
    assert response.json()["status"] == "down"


def test_openapi_and_docs(client):
    spec = client.get("/api/openapi.json").json()
    assert "/api/kpis" in spec["paths"] and "/api/vehicles/geojson" in spec["paths"]
    assert client.get("/api/docs").status_code == 200


def test_prometheus_metrics(client):
    client.get("/api/kpis")
    text = client.get("/metrics").text
    assert 'mobility_dependency_up{name="postgres"} 1.0' in text
    assert 'mobility_cassandra_node_up{address="10.0.0.1"} 1.0' in text
    assert "mobility_last_ingestion_timestamp_seconds" in text
    assert "http_requests_total" in text


def test_metrics_when_postgres_down(make_client):
    broken = create_engine("sqlite+pysqlite:////nonexistent/dir/db.sqlite")
    text = make_client(broken).get("/metrics").text
    assert 'mobility_dependency_up{name="postgres"} 0.0' in text
    assert 'mobility_dependency_up{name="cassandra"} 0.0' in text
