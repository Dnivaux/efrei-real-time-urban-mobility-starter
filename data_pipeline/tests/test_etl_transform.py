from datetime import timedelta

import pandas as pd
import pytest
from etl.transform import (
    compute_fleet_stats,
    dataframe_to_records,
    normalize_battery,
    normalize_range_km,
    transform_vehicle_types,
    transform_vehicles,
    transform_weather,
)
from etl_fixtures import NOW_TS, make_bike


def test_normalize_battery_units():
    result = normalize_battery(pd.Series([0.123, 1, 0, 55, 100, 150, -0.1, "abc", None]))
    assert result.tolist()[:5] == [12.3, 100.0, 0.0, 55.0, 100.0]
    assert result.iloc[5:].isna().all()


def test_normalize_range_km():
    result = normalize_range_km(pd.Series([12346, 0, -5, None, "x"]))
    assert result.tolist()[:2] == [12.35, 0.0]
    assert result.iloc[2:].isna().all()


def test_transform_vehicles_derives_business_columns(raw_bikes, now):
    df, report = transform_vehicles(raw_bikes, now=now)
    assert report.raw_count == 5 and report.valid_count == 5
    by_id = df.set_index("vehicle_id")
    assert by_id.loc["bike-001", "battery_pct"] == 12.0
    assert by_id.loc["bike-001", "battery_level"] == "critical"
    assert by_id.loc["bike-001", "range_km"] == 8.0
    assert by_id.loc["bike-002", "battery_level"] == "low"
    assert by_id.loc["bike-002", "status"] == "reserved"
    assert not by_id.loc["bike-002", "is_available"]
    assert by_id.loc["bike-003", "status"] == "disabled"
    assert by_id.loc["bike-004", "battery_pct"] == 75.0
    assert by_id.loc["bike-005", "battery_level"] == "unknown"
    assert by_id.loc["bike-001", "is_available"]
    assert str(by_id.loc["bike-001", "last_reported"].tz) == "UTC"


def test_transform_rejects_invalid_records(now):
    raw = [
        make_bike(1),
        make_bike(1, last_reported=NOW_TS - 10, current_fuel_percent=0.8),  # doublon plus récent
        make_bike(2, bike_id=None),
        make_bike(3, bike_id="  "),
        make_bike(4, lat=0, lon=0),
        make_bike(5, lat="abc"),
        make_bike(6, last_reported=NOW_TS + 10 * 3600),  # futur
        make_bike(7, last_reported=NOW_TS - 5 * 3600),  # obsolète
        make_bike(8, current_fuel_percent=3.5e3, current_range_meters=-1),
        "not-a-dict",
    ]
    df, report = transform_vehicles(raw, now=now, stale_after=timedelta(hours=1))
    assert report.missing_id == 2
    assert report.invalid_coordinates == 2
    assert report.duplicates == 1
    assert report.invalid_timestamp == 1
    assert report.invalid_battery == 1
    assert report.invalid_range == 1
    assert report.stale == 2  # futur (date nulle) + obsolète
    assert df.set_index("vehicle_id").loc["bike-001", "battery_pct"] == 80.0
    assert report.valid_count == len(df) == 4
    assert report.to_dict()["rejected_count"] == report.raw_count - 4


def test_transform_handles_missing_columns_and_empty(now):
    df, report = transform_vehicles([], now=now)
    assert df.empty and report.raw_count == 0
    df, report = transform_vehicles([{"bike_id": "x", "lat": 48.86, "lon": 2.35}], now=now)
    row = df.iloc[0]
    assert row["vehicle_type_id"] == "unknown"
    assert not row["is_disabled"] and row["is_available"] and row["is_stale"]


@pytest.mark.parametrize(
    ("value", "expected"),
    [(1, True), (0, False), ("yes", True), ("NO", False), (None, False), ("?", False)],
)
def test_boolean_normalization(now, value, expected):
    df, _ = transform_vehicles([make_bike(1, is_disabled=value)], now=now)
    assert bool(df.iloc[0]["is_disabled"]) is expected


def test_transform_vehicle_types():
    types = transform_vehicle_types(
        [
            {
                "vehicle_type_id": "dott_bicycle",
                "form_factor": "bicycle",
                "max_range_meters": 100000,
                "propulsion_type": "electric_assist",
            },
            {"vehicle_type_id": "x", "max_range_meters": "n/a"},
            {"form_factor": "scooter"},
            "junk",
        ]
    )
    assert types == [
        {
            "vehicle_type_id": "dott_bicycle",
            "form_factor": "bicycle",
            "propulsion_type": "electric_assist",
            "max_range_km": 100.0,
        },
        {
            "vehicle_type_id": "x",
            "form_factor": None,
            "propulsion_type": None,
            "max_range_km": None,
        },
    ]


def test_transform_weather(weather_payload):
    weather = transform_weather(weather_payload)
    assert weather["temperature_c"] == 7.5
    assert weather["humidity_pct"] == 81
    assert weather["observed_at"].tzinfo is not None


def test_transform_weather_invalid_values(weather_payload):
    weather_payload["current"].update(
        relative_humidity_2m=140, precipitation=-1, temperature_2m="x"
    )
    weather = transform_weather(weather_payload)
    assert weather["humidity_pct"] is None
    assert weather["precipitation_mm"] is None
    assert weather["temperature_c"] is None
    assert transform_weather({"current": {"time": None}}) is None
    assert transform_weather({}) is None


def test_compute_fleet_stats(raw_bikes, now):
    df, _ = transform_vehicles(raw_bikes, now=now)
    stats = compute_fleet_stats(df)
    assert stats.total == 5
    assert stats.available == 3
    assert stats.disabled == 1 and stats.reserved == 1
    assert (stats.critical, stats.low, stats.ok) == (1, 1, 2)
    assert stats.avg_battery_pct == pytest.approx((12 + 35 + 90 + 75) / 4, abs=0.01)


def test_compute_fleet_stats_empty(now):
    df, _ = transform_vehicles([], now=now)
    stats = compute_fleet_stats(df)
    assert stats.total == 0 and stats.avg_battery_pct is None


def test_dataframe_to_records_native_types(raw_bikes, now):
    df, _ = transform_vehicles(raw_bikes, now=now)
    records = dataframe_to_records(df)
    rec = next(r for r in records if r["vehicle_id"] == "bike-005")
    assert rec["battery_pct"] is None and rec["range_km"] is None
    assert isinstance(records[0]["is_available"], bool)
    assert type(records[0]["lat"]) is float
    df2 = pd.DataFrame({"n": pd.Series([1], dtype="int64")})
    assert type(dataframe_to_records(df2)[0]["n"]) is int
