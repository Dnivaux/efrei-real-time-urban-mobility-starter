from datetime import timedelta

from api_fixtures import NOW, FakeCassandra


def test_kpis(client):
    k = client.get("/api/kpis").json()
    assert k["total_vehicles"] == 8
    assert k["available_vehicles"] == 6
    assert k["critical_vehicles"] == 2
    assert k["low_vehicles"] == 2
    assert k["disabled_vehicles"] == 1
    assert k["reserved_vehicles"] == 1
    assert k["average_battery_pct"] == round((5 + 15 + 25 + 35 + 55 + 75 + 95 + 100) / 8, 1)
    assert k["average_range_km"] == round((4 + 12 + 20 + 28 + 45 + 60 + 77 + 95) / 8, 1)
    assert k["availability_rate_pct"] == 75.0
    assert k["last_ingestion_at"] is not None and k["data_age_seconds"] >= 0


def test_kpis_with_filters_and_empty_result(client):
    assert client.get("/api/kpis", params={"battery_max": 20}).json()["total_vehicles"] == 2
    empty = client.get("/api/kpis", params={"q": "zz"}).json()
    assert empty["total_vehicles"] == 0
    assert empty["average_battery_pct"] is None and empty["availability_rate_pct"] is None


def test_kpis_without_data(engine, make_client):
    k = make_client(engine).get("/api/kpis").json()
    assert k["total_vehicles"] == 0 and k["last_ingestion_at"] is None


def test_battery_distribution(client):
    body = client.get("/api/stats/battery-distribution").json()
    assert body["unit"] == "%" and body["total"] == 8 and len(body["buckets"]) == 10
    assert body["buckets"][0]["level"] == "critical" and body["buckets"][0]["count"] == 1
    assert body["buckets"][2]["level"] == "low"
    assert body["buckets"][9]["count"] == 2  # 95 % et 100 %


def test_range_distribution(client):
    body = client.get("/api/stats/range-distribution").json()
    assert body["unit"] == "km" and body["total"] == 8
    assert sum(b["count"] for b in body["buckets"]) == 8
    assert body["buckets"][-1]["count"] > 0


def test_range_distribution_empty(engine, make_client):
    body = make_client(engine).get("/api/stats/range-distribution").json()
    assert body["total"] == 0 and len(body["buckets"]) == 1


def test_status_and_levels(client):
    status = {s["key"]: s["count"] for s in client.get("/api/stats/status").json()}
    assert status == {"available": 6, "reserved": 1, "disabled": 1}
    levels = {s["key"]: s["count"] for s in client.get("/api/stats/battery-levels").json()}
    assert levels == {"critical": 2, "low": 2, "ok": 4}


def test_fleet_history_from_cassandra(client):
    body = client.get("/api/history/fleet", params={"hours": 3}).json()
    assert body["source"] == "cassandra" and len(body["points"]) == 2
    assert body["points"][0]["ingested_at"] < body["points"][1]["ingested_at"]


def test_fleet_history_falls_back_to_postgres(seeded_engine, make_client):
    client = make_client(seeded_engine, FakeCassandra(fail=True))
    body = client.get("/api/history/fleet", params={"hours": 3}).json()
    assert body["source"] == "postgres" and len(body["points"]) == 2
    assert body["points"][-1]["critical"] == 2 and body["points"][-1]["temperature_c"] == 6.0
    no_cass = make_client(seeded_engine).get("/api/history/fleet").json()
    assert no_cass["source"] == "postgres"


def test_fleet_history_explicit_period_and_downsampling(seeded_engine, make_client):
    client = make_client(seeded_engine)
    start = (NOW - timedelta(hours=5)).isoformat()
    end = (NOW + timedelta(minutes=1)).isoformat()
    body = client.get(
        "/api/history/fleet", params={"start": start, "end": end, "max_points": 10}
    ).json()
    assert len(body["points"]) == 2


def test_fleet_history_validation(client):
    end = NOW.isoformat()
    assert client.get("/api/history/fleet", params={"start": end, "end": end}).status_code == 422
    start = (NOW - timedelta(days=40)).isoformat()
    assert client.get("/api/history/fleet", params={"start": start, "end": end}).status_code == 422
