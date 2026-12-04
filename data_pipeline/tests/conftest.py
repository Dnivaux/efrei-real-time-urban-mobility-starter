from __future__ import annotations

import pytest
from etl_fixtures import NOW, FakeSession, make_bike
from sqlalchemy import create_engine
from sqlalchemy.pool import StaticPool

from mobility_common.db.schema import metadata


@pytest.fixture
def now():
    return NOW


@pytest.fixture
def raw_bikes():
    return [
        make_bike(1, current_fuel_percent=0.12, current_range_meters=8000),
        make_bike(2, current_fuel_percent=0.35, is_reserved=True),
        make_bike(3, current_fuel_percent=0.9, is_disabled="true"),
        make_bike(4, current_fuel_percent=75),  # déjà en pourcentage
        make_bike(5, current_fuel_percent=None, current_range_meters=None),
    ]


@pytest.fixture
def weather_payload():
    return {
        "current": {
            "time": "2026-12-04T09:45",
            "temperature_2m": 7.5,
            "relative_humidity_2m": 81,
            "precipitation": 0.2,
            "wind_speed_10m": 14.4,
        }
    }


@pytest.fixture
def engine():
    eng = create_engine(
        "sqlite+pysqlite://", poolclass=StaticPool, connect_args={"check_same_thread": False}
    )
    metadata.create_all(eng)
    yield eng
    eng.dispose()


@pytest.fixture
def fake_session_factory():
    return FakeSession
