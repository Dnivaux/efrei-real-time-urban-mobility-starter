import pytest
from api_fixtures import FakeCassandra


def test_list_vehicles_sorted_by_battery(client):
    body = client.get("/api/vehicles").json()
    assert body["total"] == 8
    batteries = [v["battery_pct"] for v in body["items"]]
    assert batteries == sorted(batteries)
    first = body["items"][0]
    assert first["battery_level"] == "critical" and first["ingested_at"].endswith(("Z", "+00:00"))


def test_critical_use_case_battery_below_20(client):
    body = client.get("/api/vehicles", params={"battery_max": 20}).json()
    assert body["total"] == 2
    assert all(v["battery_pct"] < 20 for v in body["items"])


@pytest.mark.parametrize(
    ("params", "expected"),
    [
        ({"battery_min": 50}, 4),
        ({"range_min": 40, "range_max": 80}, 3),
        ({"available": "true"}, 6),
        ({"available": "false"}, 2),
        ({"status": "reserved"}, 1),
        ({"status": "reserved,disabled"}, 2),
        ({"level": ["critical", "low"]}, 4),
        ({"vehicle_type": "dott_scooter"}, 1),
        ({"bbox": "2.30,48.85,2.40,48.90"}, 7),
        ({"q": "v-00"}, 8),
        ({"q": "v-008"}, 1),
        ({"q": "v_0"}, 0),
        ({"include_stale": "false"}, 8),
    ],
)
def test_vehicle_filters(client, params, expected):
    assert client.get("/api/vehicles", params=params).json()["total"] == expected


@pytest.mark.parametrize("sort", ["battery_desc", "range_asc", "range_desc", "recent"])
def test_sort_options(client, sort):
    assert client.get("/api/vehicles", params={"sort": sort, "limit": 3}).status_code == 200


def test_pagination(client):
    page = client.get("/api/vehicles", params={"limit": 3, "offset": 6}).json()
    assert page["total"] == 8 and len(page["items"]) == 2


@pytest.mark.parametrize(
    "params",
    [
        {"battery_min": 60, "battery_max": 20},
        {"range_min": 50, "range_max": 10},
        {"status": "flying"},
        {"level": "great"},
        {"bbox": "1,2,3"},
        {"bbox": "3,3,1,1"},
        {"bbox": "1,2,3,4,5"},
        {"bbox": "1..2,3,4,5"},
        {"battery_min": 150},
        {"limit": 0},
        {"sort": "random"},
    ],
)
def test_invalid_filters_return_422(client, params):
    assert client.get("/api/vehicles", params=params).status_code == 422


def test_geojson(client):
    body = client.get("/api/vehicles/geojson", params={"level": "critical"}).json()
    assert body["type"] == "FeatureCollection" and body["count"] == 2
    feature = body["features"][0]
    assert feature["geometry"]["type"] == "Point"
    assert set(feature["properties"]) >= {"id", "battery", "range", "level", "status"}
    assert body["ingested_at"] is not None


def test_vehicle_detail_and_404(client):
    assert client.get("/api/vehicles/v-001").json()["battery_pct"] == 5.0
    assert client.get("/api/vehicles/unknown").status_code == 404
    assert client.get("/api/vehicles/bad id!").status_code == 422


def test_vehicle_history_from_cassandra(client):
    body = client.get("/api/vehicles/v-001/history", params={"hours": 6}).json()
    assert body["source"] == "cassandra" and len(body["points"]) == 3
    times = [p["ingested_at"] for p in body["points"]]
    assert times == sorted(times)


def test_vehicle_history_unavailable(seeded_engine, make_client):
    assert make_client(seeded_engine).get("/api/vehicles/v-001/history").status_code == 503
    failing = make_client(seeded_engine, FakeCassandra(fail=True))
    assert failing.get("/api/vehicles/v-001/history").status_code == 503


def test_vehicle_types(client):
    types = {t["vehicle_type_id"]: t for t in client.get("/api/vehicle-types").json()}
    assert types["dott_bicycle"]["count"] == 7 and types["dott_bicycle"]["form_factor"] == "bicycle"
    assert types["dott_scooter"]["count"] == 1
