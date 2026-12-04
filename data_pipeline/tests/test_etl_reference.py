"""Référentiels GBFS : stations, zones réglementées et tarifs."""

from datetime import timedelta

from etl.extract import DottClient, ReferenceData
from etl.load_postgres import PostgresLoader
from etl.pipeline import Pipeline
from etl.transform import transform_pricing_plans, transform_stations, transform_zones
from etl_fixtures import NOW, FakeResponse
from sqlalchemy import func, select
from test_etl_pipeline import StaticVehicles, StaticWeather

from mobility_common.db.schema import geofencing_zones, parking_stations, pricing_plans
from mobility_common.rules import ZoneCategory, zone_category

DISCOVERY = "https://gbfs.test/gbfs.json"
URLS = {
    name: f"https://gbfs.test/{name}.json"
    for name in ("station_information", "geofencing_zones", "system_pricing_plans", "vehicle_types")
}
SQUARE = [[[2.35, 48.85], [2.36, 48.85], [2.36, 48.86], [2.35, 48.85]]]


def zone(rules, geometry_type="MultiPolygon", coords=None, name=None):
    props = {"rules": rules} | ({"name": name} if name else {})
    return {
        "type": "Feature",
        "properties": props,
        "geometry": {"type": geometry_type, "coordinates": coords or [SQUARE]},
    }


STATIONS = [
    {"station_id": "s1", "name": "id_1", "lat": 48.86, "lon": 2.35, "vehicle_capacity": {"b": 3}},
    {"station_id": "s1", "name": "id_1", "lat": 48.86, "lon": 2.35, "vehicle_capacity": {"b": 4}},
    {"station_id": "s2", "lat": "48.87", "lon": "2.36", "capacity": 5, "is_virtual_station": True},
    {"station_id": "s3", "lat": 48.88, "lon": 2.37, "vehicle_capacity": {"b": "x"}},
    {"station_id": "s4", "lat": 48.88, "lon": 2.37, "capacity": -2},
    {"station_id": "", "lat": 48.86, "lon": 2.35},
    {"station_id": "far", "lat": 45.0, "lon": 2.35},
    {"station_id": "nolat", "lon": 2.35},
]
ZONES = [
    zone([{"ride_allowed": False, "ride_through_allowed": False}]),
    zone(
        [{"maximum_speed_kph": 25, "ride_allowed": False, "station_parking": True}],
        coords=[[[[2.2, 48.8], [2.4, 48.8], [2.4, 48.9], [2.2, 48.8]]]],
        name="Paris",
    ),
    zone([{"maximum_speed_kph": 10}, {"maximum_speed_kph": 16}], coords=[[[[2.3, 48.8]]]]),
    zone([{"maximum_speed_kph": 16}], geometry_type="Polygon", coords=SQUARE),
    zone([{"maximum_speed_kph": 19}, "invalide"], coords=[[[[2.1, 48.7]]]]),
    zone([{"maximum_speed_kph": 19}]),  # doublon géométrique du premier : dédoublonné
    {"type": "Feature", "properties": {}, "geometry": {"type": "Point", "coordinates": [2, 48]}},
    {"type": "Feature", "properties": {}, "geometry": {"type": "Polygon", "coordinates": []}},
]
PLANS = [
    {
        "plan_id": "p1",
        "name": "paris",
        "currency": "eur",
        "price": 1,
        "per_min_pricing": [{"start": 0, "rate": "x"}, {"start": 1, "rate": 0.35}],
        "description": "1 EUR + 0.35 EUR/min",
    },
    {"plan_id": "p2", "currency": "EUR", "price": 0},
    {"plan_id": "bad", "currency": "EURO", "price": 1},
    {"plan_id": "neg", "currency": "EUR", "price": -1},
    {"currency": "EUR", "price": 1},
]
TYPES = [
    {"vehicle_type_id": "dott_bicycle", "pricing_plan_ids": ["p1"]},
    {"pricing_plan_ids": ["p1"]},
    {"vehicle_type_id": "t2"},
]


def test_zone_category_rules():
    assert zone_category(True, False, 19) is ZoneCategory.NO_RIDE
    assert zone_category(False, True, 25) is ZoneCategory.STATION_ONLY
    assert zone_category(True, True, 10) is ZoneCategory.SLOW
    assert zone_category(True, True, 16) is ZoneCategory.REDUCED
    assert zone_category(True, True, 19) is ZoneCategory.STANDARD
    assert zone_category(True, True, None) is ZoneCategory.STANDARD


def test_transform_stations_cleans_and_deduplicates():
    stations = {s["station_id"]: s for s in transform_stations(STATIONS)}
    assert sorted(stations) == ["s1", "s2", "s3", "s4"]
    assert stations["s1"]["capacity"] == 4  # la dernière remontée l'emporte
    assert stations["s2"] == {
        "station_id": "s2",
        "name": None,
        "lat": 48.87,
        "lon": 2.36,
        "capacity": 5,
        "is_virtual": True,
    }
    assert stations["s3"]["capacity"] is None
    assert stations["s4"]["capacity"] is None


def test_transform_zones_categories_and_rules():
    zones = transform_zones(ZONES)
    assert len(zones) == 5
    by_category = {}
    for z in zones:
        by_category.setdefault(z["category"], []).append(z)
    assert sorted(by_category) == ["no_ride", "reduced", "slow", "standard", "station_only"]
    paris = by_category["station_only"][0]
    assert paris["name"] == "Paris" and paris["station_parking"] is True
    assert paris["max_speed_kph"] == 25
    assert by_category["slow"][0]["max_speed_kph"] == 10  # règle la plus contraignante
    assert by_category["reduced"][0]["geometry"]["type"] == "Polygon"
    assert all(len(z["zone_id"]) == 16 for z in zones)
    # empreinte stable d'une exécution à l'autre
    assert [z["zone_id"] for z in transform_zones(ZONES)] == [z["zone_id"] for z in zones]


def test_transform_pricing_plans():
    plans = transform_pricing_plans(PLANS, TYPES)
    assert [p["plan_id"] for p in plans] == ["p1", "p2"]
    assert plans[0] == {
        "plan_id": "p1",
        "name": "paris",
        "currency": "EUR",
        "unlock_price": 1.0,
        "per_minute_price": 0.35,
        "description": "1 EUR + 0.35 EUR/min",
        "vehicle_type_ids": ["dott_bicycle"],
    }
    assert plans[1]["per_minute_price"] is None and plans[1]["vehicle_type_ids"] == []
    assert transform_pricing_plans(PLANS)[0]["vehicle_type_ids"] == []


def discovery(*names):
    feeds = [{"name": n, "url": URLS[n]} for n in names]
    return FakeResponse({"data": {"en": {"feeds": feeds}}})


def test_fetch_reference_all_feeds(fake_session_factory):
    session = fake_session_factory(
        {
            DISCOVERY: discovery(*URLS),
            URLS["station_information"]: FakeResponse({"data": {"stations": STATIONS + [1]}}),
            URLS["geofencing_zones"]: FakeResponse(
                {"data": {"geofencing_zones": {"type": "FeatureCollection", "features": ZONES}}}
            ),
            URLS["system_pricing_plans"]: FakeResponse({"data": {"plans": PLANS}}),
            URLS["vehicle_types"]: FakeResponse({"data": {"vehicle_types": TYPES}}),
        }
    )
    reference = DottClient(session, DISCOVERY).fetch_reference()
    assert len(reference.stations) == len(STATIONS)  # les non-objets sont ignorés
    assert len(reference.zones) == len(ZONES)
    assert reference.pricing_plans == PLANS
    assert reference.vehicle_types == TYPES
    assert reference.errors == []


def test_fetch_reference_partial_and_missing(fake_session_factory):
    session = fake_session_factory(
        {
            DISCOVERY: discovery("station_information", "geofencing_zones"),
            URLS["station_information"]: FakeResponse(status=503),
            URLS["geofencing_zones"]: FakeResponse({"data": {"geofencing_zones": None}}),
        }
    )
    reference = DottClient(session, DISCOVERY).fetch_reference()
    assert reference.stations is None and reference.zones is None
    assert reference.pricing_plans is None and reference.vehicle_types == []
    assert len(reference.errors) == 2
    assert "station_information" in reference.errors[0]


def test_fetch_reference_discovery_down(fake_session_factory):
    reference = DottClient(fake_session_factory({}), DISCOVERY).fetch_reference()
    assert reference.stations is None
    assert "indisponibles" in reference.errors[0]


def count(engine, table):
    with engine.connect() as conn:
        return conn.execute(select(func.count()).select_from(table)).scalar()


def test_load_reference_replaces_and_keeps_on_missing(engine):
    loader = PostgresLoader(engine)
    stations, zones = transform_stations(STATIONS), transform_zones(ZONES)
    plans = transform_pricing_plans(PLANS, TYPES)
    loader.load_reference(refreshed_at=NOW, stations=stations, zones=zones, pricing=plans)
    assert (count(engine, parking_stations), count(engine, geofencing_zones)) == (4, 5)
    assert count(engine, pricing_plans) == 2
    # None (flux en panne) et liste vide (flux suspect) conservent l'existant
    loader.load_reference(refreshed_at=NOW, stations=stations[:1], zones=None, pricing=[])
    assert count(engine, parking_stations) == 1
    assert count(engine, geofencing_zones) == 5
    assert count(engine, pricing_plans) == 2


class StaticReference:
    def __init__(self, data=None, error=None):
        self.data, self.error, self.calls = data, error, 0

    def fetch_reference(self):
        self.calls += 1
        if self.error:
            raise self.error
        return self.data


def make_pipeline(engine, raw_bikes, weather_payload, reference):
    return Pipeline(
        vehicle_source=StaticVehicles(raw_bikes),
        weather_source=StaticWeather(weather_payload),
        postgres=PostgresLoader(engine),
        reference_source=reference,
        reference_refresh=timedelta(minutes=60),
    )


def test_pipeline_refreshes_reference_on_schedule(engine, raw_bikes, weather_payload):
    reference = StaticReference(
        ReferenceData(stations=STATIONS, zones=ZONES, pricing_plans=PLANS, vehicle_types=TYPES)
    )
    pipeline = make_pipeline(engine, raw_bikes, weather_payload, reference)
    assert pipeline.run_once(now=NOW).status == "success"
    pipeline.run_once(now=NOW + timedelta(minutes=30))
    assert reference.calls == 1  # pas encore à échéance
    pipeline.run_once(now=NOW + timedelta(minutes=61))
    assert reference.calls == 2
    assert count(engine, parking_stations) == 4


def test_pipeline_reference_errors_are_not_blocking(engine, raw_bikes, weather_payload):
    partial = StaticReference(ReferenceData(zones=ZONES, errors=["Flux station_information : x"]))
    result = make_pipeline(engine, raw_bikes, weather_payload, partial).run_once(now=NOW)
    assert result.status == "partial" and result.vehicles_valid == len(raw_bikes)
    assert count(engine, geofencing_zones) == 5 and count(engine, parking_stations) == 0

    broken = StaticReference(error=RuntimeError("boom"))
    pipeline = make_pipeline(engine, raw_bikes, weather_payload, broken)
    result = pipeline.run_once(now=NOW)
    assert result.status == "partial"
    assert any("Référentiels non rafraîchis" in e for e in result.errors)
    pipeline.run_once(now=NOW + timedelta(minutes=1))
    assert broken.calls == 2  # un échec ne repousse pas le prochain essai
