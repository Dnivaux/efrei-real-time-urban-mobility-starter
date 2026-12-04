"""Endpoints des référentiels : /api/stations, /api/zones, /api/pricing."""

from api_fixtures import NOW
from etl.load_postgres import PostgresLoader
from etl.transform import transform_pricing_plans, transform_stations, transform_zones

SQUARE = [[[2.35, 48.85], [2.36, 48.85], [2.36, 48.86], [2.35, 48.85]]]


def seed_reference(engine):
    stations = transform_stations(
        [
            {"station_id": "s1", "name": "id_1", "lat": 48.86, "lon": 2.35, "capacity": 3},
            {"station_id": "s2", "lat": 48.90, "lon": 2.40, "vehicle_capacity": {"b": 5}},
        ]
    )
    zones = transform_zones(
        [
            {
                "properties": {"rules": [{"ride_through_allowed": False}]},
                "geometry": {"type": "Polygon", "coordinates": SQUARE},
            },
            {
                "properties": {"rules": [{"maximum_speed_kph": 10}]},
                "geometry": {"type": "MultiPolygon", "coordinates": [SQUARE]},
            },
        ]
    )
    plans = transform_pricing_plans(
        [{"plan_id": "p1", "currency": "EUR", "price": 1, "per_min_pricing": [{"rate": 0.35}]}],
        [{"vehicle_type_id": "dott_bicycle", "pricing_plan_ids": ["p1"]}],
    )
    PostgresLoader(engine).load_reference(
        refreshed_at=NOW, stations=stations, zones=zones, pricing=plans
    )


def test_stations_geojson_and_bbox(seeded_engine, make_client):
    seed_reference(seeded_engine)
    client = make_client(seeded_engine)
    body = client.get("/api/stations").json()
    assert body["type"] == "FeatureCollection" and body["count"] == 2
    assert body["refreshed_at"].startswith(NOW.strftime("%Y-%m-%dT%H:%M"))
    first = body["features"][0]
    assert first["geometry"] == {"type": "Point", "coordinates": [2.35, 48.86]}
    assert first["properties"] == {"id": "s1", "name": "id_1", "capacity": 3}
    in_box = client.get("/api/stations", params={"bbox": "2.3,48.8,2.37,48.87"}).json()
    assert [f["properties"]["id"] for f in in_box["features"]] == ["s1"]
    assert client.get("/api/stations", params={"bbox": "3,48,2,49"}).status_code == 422


def test_zones_geojson_filter_and_summary(seeded_engine, make_client):
    seed_reference(seeded_engine)
    client = make_client(seeded_engine)
    body = client.get("/api/zones").json()
    assert body["count"] == 2
    props = {f["properties"]["category"]: f["properties"] for f in body["features"]}
    assert props["no_ride"]["label"] == "Circulation interdite"
    assert props["no_ride"]["ride_through_allowed"] is False
    assert props["slow"]["max_speed_kph"] == 10
    only = client.get("/api/zones", params={"category": "no_ride"}).json()
    assert only["count"] == 1 and only["features"][0]["geometry"]["type"] == "Polygon"
    assert client.get("/api/zones", params={"category": "nope"}).status_code == 422
    summary = {z["category"]: z["count"] for z in client.get("/api/zones/summary").json()}
    assert summary == {"no_ride": 1, "station_only": 0, "slow": 1, "reduced": 0, "standard": 0}


def test_pricing(seeded_engine, make_client):
    seed_reference(seeded_engine)
    plans = make_client(seeded_engine).get("/api/pricing").json()
    assert len(plans) == 1
    assert plans[0]["unlock_price"] == 1.0 and plans[0]["per_minute_price"] == 0.35
    assert plans[0]["vehicle_type_ids"] == ["dott_bicycle"]


def test_reference_empty_database(empty_engine, make_client):
    client = make_client(empty_engine)
    assert client.get("/api/stations").json() == {
        "type": "FeatureCollection",
        "features": [],
        "count": 0,
        "refreshed_at": None,
    }
    assert client.get("/api/zones").json()["count"] == 0
    assert client.get("/api/pricing").json() == []
