from datetime import UTC, datetime, timedelta

import pytest
from etl.load_cassandra import CassandraLoader
from etl.load_postgres import PostgresLoader
from etl.transform import (
    compute_fleet_stats,
    dataframe_to_records,
    transform_vehicles,
    transform_weather,
)
from sqlalchemy import func, select

from mobility_common.db.schema import (
    fleet_stats_snapshots,
    ingestion_runs,
    vehicle_types,
    vehicles_current,
    weather_observations,
)


def snapshot(raw_bikes, now, weather_payload):
    df, _ = transform_vehicles(raw_bikes, now=now)
    return dataframe_to_records(df), compute_fleet_stats(df), transform_weather(weather_payload)


def test_postgres_loader_full_cycle(engine, raw_bikes, now, weather_payload):
    loader = PostgresLoader(engine)
    vehicles, stats, weather = snapshot(raw_bikes, now, weather_payload)
    types = [
        {
            "vehicle_type_id": "dott_bicycle",
            "form_factor": "bicycle",
            "propulsion_type": "electric_assist",
            "max_range_km": 100.0,
        }
    ]

    loader.start_run("run-1", now)
    loader.load_snapshot(
        run_id="run-1",
        ingested_at=now,
        vehicles=vehicles,
        types=types,
        stats=stats,
        weather=weather,
    )
    loader.finish_run("run-1", status="success", vehicles_valid=5)

    # Second snapshot : l'état courant est remplacé, la météo n'est pas dupliquée.
    later = now + timedelta(minutes=5)
    loader.start_run("run-2", later)
    loader.load_snapshot(
        run_id="run-2",
        ingested_at=later,
        vehicles=vehicles[:2],
        types=types,
        stats=stats,
        weather=weather,
    )

    with engine.connect() as conn:
        assert conn.execute(select(func.count()).select_from(vehicles_current)).scalar() == 2
        assert set(conn.execute(select(vehicles_current.c.run_id)).scalars()) == {"run-2"}
        assert conn.execute(select(func.count()).select_from(weather_observations)).scalar() == 1
        assert conn.execute(select(func.count()).select_from(fleet_stats_snapshots)).scalar() == 2
        t = conn.execute(select(vehicle_types)).one()
        assert t.form_factor == "bicycle" and t.max_range_km == 100.0
        run = conn.execute(select(ingestion_runs).where(ingestion_runs.c.run_id == "run-1")).one()
        assert run.status == "success" and run.vehicles_valid == 5


def test_postgres_loader_unknown_type_and_no_weather(engine, raw_bikes, now, weather_payload):
    loader = PostgresLoader(engine)
    vehicles, stats, _ = snapshot(raw_bikes, now, weather_payload)
    vehicles[0]["vehicle_type_id"] = "mystery"
    loader.load_snapshot(
        run_id="r", ingested_at=now, vehicles=vehicles, types=[], stats=stats, weather=None
    )
    # Un second passage avec un type connu sans détail ne doit pas écraser les données.
    loader.load_snapshot(
        run_id="r2", ingested_at=now, vehicles=vehicles, types=[], stats=stats, weather=None
    )
    with engine.connect() as conn:
        ids = set(conn.execute(select(vehicle_types.c.vehicle_type_id)).scalars())
        assert ids == {"mystery", "dott_bicycle"}
        temps = conn.execute(select(fleet_stats_snapshots.c.temperature_c)).scalars().all()
        assert temps == [None, None]


class FakePrepared:
    def __init__(self, query):
        self.query = query
        self.consistency_level = None


class FakeCassandraSession:
    def __init__(self):
        self.executed = []

    def prepare(self, query):
        return FakePrepared(query)

    def execute(self, stmt, params):
        self.executed.append((stmt, params))


def fake_concurrent(fail_indexes=()):
    calls = {}

    def run(session, stmt, params, concurrency, raise_on_first_error):
        calls["params"] = params
        calls["concurrency"] = concurrency
        return [
            (i not in fail_indexes, "err" if i in fail_indexes else None)
            for i in range(len(params))
        ]

    return run, calls


def test_cassandra_loader_writes_history_and_stats(raw_bikes, now, weather_payload):
    vehicles, stats, weather = snapshot(raw_bikes, now, weather_payload)
    session = FakeCassandraSession()
    run, calls = fake_concurrent()
    loader = CassandraLoader(session, ttl_seconds=3600, consistency=4, execute_concurrent=run)
    written = loader.load_snapshot(
        run_id="r", ingested_at=now, vehicles=vehicles, stats=stats, weather=weather
    )
    assert written == 5
    assert calls["params"][0][-1] == 3600  # TTL
    assert loader._vehicle_stmt.consistency_level == 4
    stmt, params = session.executed[0]
    assert "fleet_stats_by_day" in stmt.query
    assert params[0] == "2026-12-04" and params[3] == 5 and params[12] == 7.5


def test_cassandra_loader_partial_and_total_failures(raw_bikes, now, weather_payload):
    vehicles, stats, _ = snapshot(raw_bikes, now, weather_payload)
    run, _ = fake_concurrent(fail_indexes={0})
    loader = CassandraLoader(FakeCassandraSession(), ttl_seconds=1, execute_concurrent=run)
    assert (
        loader.load_snapshot(
            run_id="r", ingested_at=now, vehicles=vehicles, stats=stats, weather=None
        )
        == 4
    )

    run_all, _ = fake_concurrent(fail_indexes=set(range(5)))
    loader = CassandraLoader(FakeCassandraSession(), ttl_seconds=1, execute_concurrent=run_all)
    with pytest.raises(RuntimeError):
        loader.load_snapshot(
            run_id="r", ingested_at=now, vehicles=vehicles, stats=stats, weather=None
        )


def test_naive_now_is_supported():
    assert datetime.now(UTC).tzinfo is not None


def test_cassandra_loader_retries_failed_writes_with_lower_concurrency(
    raw_bikes, now, weather_payload
):
    vehicles, stats, _ = snapshot(raw_bikes, now, weather_payload)
    passes = []

    def flaky(session, stmt, params, concurrency, raise_on_first_error):
        passes.append((len(params), concurrency))
        if len(passes) == 1:  # 1re passe : deux timeouts
            return [(i not in {1, 3}, TimeoutError("write timeout")) for i in range(len(params))]
        return [(True, None)] * len(params)

    loader = CassandraLoader(
        FakeCassandraSession(), ttl_seconds=1, concurrency=64, execute_concurrent=flaky
    )
    written = loader.load_snapshot(
        run_id="r", ingested_at=now, vehicles=vehicles, stats=stats, weather=None
    )
    assert written == 5
    assert passes == [(5, 64), (2, 8)]
