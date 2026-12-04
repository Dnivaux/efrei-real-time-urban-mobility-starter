import threading

from etl.http import SourceError
from etl.load_postgres import PostgresLoader
from etl.pipeline import Pipeline
from etl.scheduler import run_forever
from sqlalchemy import select

from mobility_common.db.schema import ingestion_runs, vehicles_current


class StaticVehicles:
    def __init__(self, bikes, error=None):
        self.bikes, self.error = bikes, error

    def fetch(self):
        if self.error:
            raise self.error
        return self.bikes, [{"vehicle_type_id": "dott_bicycle", "form_factor": "bicycle"}]


class StaticWeather:
    def __init__(self, payload, error=None):
        self.payload, self.error = payload, error

    def fetch(self):
        if self.error:
            raise self.error
        return self.payload


class RecordingCassandra:
    def __init__(self, error=None):
        self.error, self.calls = error, 0

    def load_snapshot(self, **kwargs):
        self.calls += 1
        if self.error:
            raise self.error
        return len(kwargs["vehicles"])


def runs(engine):
    with engine.connect() as conn:
        return conn.execute(select(ingestion_runs)).all()


def test_pipeline_success(engine, raw_bikes, weather_payload, now):
    cassandra = RecordingCassandra()
    pipeline = Pipeline(
        StaticVehicles(raw_bikes), StaticWeather(weather_payload), PostgresLoader(engine), cassandra
    )
    result = pipeline.run_once(now=now)
    assert result.status == "success" and result.vehicles_valid == 5 and result.cassandra_written
    run = runs(engine)[0]
    assert run.status == "success" and run.quality["valid_count"] == 5 and run.cassandra_written
    with engine.connect() as conn:
        assert len(conn.execute(select(vehicles_current)).all()) == 5


def test_pipeline_partial_when_weather_and_cassandra_fail(engine, raw_bikes, now):
    pipeline = Pipeline(
        StaticVehicles(raw_bikes),
        StaticWeather(None, SourceError("meteo down")),
        PostgresLoader(engine),
        RecordingCassandra(RuntimeError("cassandra down")),
    )
    result = pipeline.run_once(now=now)
    assert result.status == "partial"
    assert len(result.errors) == 2
    assert "cassandra down" in runs(engine)[0].error_message


def test_pipeline_fails_when_dott_down(engine, weather_payload, now):
    pipeline = Pipeline(
        StaticVehicles([], SourceError("dott down")),
        StaticWeather(weather_payload),
        PostgresLoader(engine),
    )
    result = pipeline.run_once(now=now)
    assert result.status == "failed"
    assert runs(engine)[0].status == "failed"


def test_pipeline_fails_when_postgres_write_fails(engine, raw_bikes, weather_payload, now):
    class BrokenLoader(PostgresLoader):
        def load_snapshot(self, **kwargs):
            raise RuntimeError("disk full")

    result = Pipeline(
        StaticVehicles(raw_bikes), StaticWeather(weather_payload), BrokenLoader(engine)
    ).run_once(now=now)
    assert result.status == "failed" and "disk full" in result.errors[0]


def test_pipeline_failure_logging_error_is_swallowed(raw_bikes, now):
    class NoDb:
        def start_run(self, *a):
            pass

        def finish_run(self, *a, **k):
            raise RuntimeError("db gone")

    result = Pipeline(StaticVehicles([], SourceError("x")), StaticWeather({}), NoDb()).run_once(
        now=now
    )
    assert result.status == "failed"


def test_run_forever_stops_and_survives_exceptions():
    stop = threading.Event()

    class Flaky:
        calls = 0

        def run_once(self):
            Flaky.calls += 1
            if Flaky.calls == 1:
                raise RuntimeError("unexpected")
            stop.set()

    assert run_forever(Flaky(), interval_seconds=0, stop_event=stop) == 2
