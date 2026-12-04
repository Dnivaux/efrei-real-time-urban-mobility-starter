from __future__ import annotations

from collections import namedtuple
from datetime import UTC, datetime, timedelta

from etl.load_postgres import PostgresLoader
from etl.transform import (
    compute_fleet_stats,
    dataframe_to_records,
    transform_vehicles,
    transform_weather,
)

NOW = datetime.now(UTC).replace(microsecond=0)


def bike(
    i, fuel, rng=30000, disabled=False, reserved=False, lat=48.86, lon=2.35, type_id="dott_bicycle"
):
    return {
        "bike_id": f"v-{i:03d}",
        "vehicle_type_id": type_id,
        "lat": lat + i * 0.0005,
        "lon": lon + i * 0.0005,
        "current_fuel_percent": fuel,
        "current_range_meters": rng,
        "is_disabled": disabled,
        "is_reserved": reserved,
        "last_reported": int(NOW.timestamp()) - 120,
    }


RAW = [
    bike(1, 0.05, 4000),
    bike(2, 0.15, 12000),
    bike(3, 0.25, 20000, reserved=True),
    bike(4, 0.35, 28000),
    bike(5, 0.55, 45000, disabled=True),
    bike(6, 0.75, 60000),
    bike(7, 0.95, 77000, type_id="dott_scooter"),
    bike(8, 1.0, 95000, lat=48.80, lon=2.25),
]

WEATHER = {
    "current": {
        "time": (NOW - timedelta(minutes=10)).strftime("%Y-%m-%dT%H:%M"),
        "temperature_2m": 6.0,
        "relative_humidity_2m": 75,
        "precipitation": 0.0,
        "wind_speed_10m": 11.0,
    }
}


def seed(engine, at=NOW, raw=RAW, run_id="run-test"):
    df, quality = transform_vehicles(raw, now=at)
    loader = PostgresLoader(engine)
    loader.start_run(run_id, at)
    loader.load_snapshot(
        run_id=run_id,
        ingested_at=at,
        vehicles=dataframe_to_records(df),
        types=[
            {
                "vehicle_type_id": "dott_bicycle",
                "form_factor": "bicycle",
                "propulsion_type": "electric_assist",
                "max_range_km": 100.0,
            }
        ],
        stats=compute_fleet_stats(df),
        weather=transform_weather(WEATHER),
    )
    loader.finish_run(
        run_id,
        status="success",
        finished_at=at,
        vehicles_raw=quality.raw_count,
        vehicles_valid=quality.valid_count,
        vehicles_rejected=0,
        quality=quality.to_dict(),
        cassandra_written=False,
    )


FleetRow = namedtuple(
    "FleetRow",
    "ingested_at total available critical low ok disabled reserved avg_battery_pct avg_range_km "
    "temperature_c precipitation_mm",
)
VehicleRow = namedtuple("VehicleRow", "ingested_at battery_pct range_km lat lon status")


class FakeCassandra:
    """Session Cassandra factice répondant aux deux requêtes de l'API."""

    def __init__(self, fail=False):
        self.fail = fail
        self.queries = []

    def execute(self, query, params):
        self.queries.append((query, params))
        if self.fail:
            raise RuntimeError("NoHostAvailable")
        if "fleet_stats_by_day" in query:
            day = params[0]
            if day != NOW.date().isoformat():
                return []
            return [
                FleetRow(
                    NOW - timedelta(minutes=m), 8, 5, 2, 2, 4, 1, 1, 55.0 - m / 10, 42.0, 6.0, 0.0
                )
                for m in (10, 5)
            ]
        return [
            VehicleRow(
                (NOW - timedelta(minutes=m)).replace(tzinfo=None),
                50 - m,
                40.0,
                48.86,
                2.35,
                "available",
            )
            for m in (10, 5, 0)
        ]


class FakeHost:
    def __init__(self, address, up):
        self.endpoint = type("E", (), {"address": address})()
        self.is_up = up


class FakeCluster:
    def __init__(self, ups=(True, True, True)):
        hosts = [FakeHost(f"10.0.0.{i}", up) for i, up in enumerate(ups)]
        self.metadata = type("M", (), {"all_hosts": lambda self: hosts})()
        self.closed = False

    def shutdown(self):
        self.closed = True
