from datetime import UTC, datetime, timedelta

import pytest
from app.config import ApiSettings
from app.repositories.history import days_between, downsample
from app.timeutils import as_utc


def test_meta(client):
    meta = client.get("/api/meta").json()
    assert meta["thresholds"] == {"critical": 20.0, "low": 40.0}
    assert "disponible" in meta["availability_rule"]
    assert {s["name"] for s in meta["sources"]} == {"Dott GBFS Paris", "Open-Meteo"}


def test_ingestion_endpoints(client, empty_engine, make_client):
    runs = client.get("/api/ingestion/runs", params={"limit": 5}).json()
    assert len(runs) == 2 and runs[0]["run_id"] == "run-test"
    latest = client.get("/api/ingestion/latest").json()
    assert latest["status"] == "success" and latest["quality"]["valid_count"] == 8
    assert make_client(empty_engine).get("/api/ingestion/latest").status_code == 404


def test_weather_endpoints(client, empty_engine, make_client):
    current = client.get("/api/weather/current").json()
    assert current["temperature_c"] == 6.0 and current["humidity_pct"] == 75
    assert len(client.get("/api/weather/history", params={"hours": 2}).json()) == 1
    assert make_client(empty_engine).get("/api/weather/current").status_code == 404


def test_cors_header(client):
    response = client.get("/api/health", headers={"Origin": "http://localhost:5173"})
    assert response.headers["access-control-allow-origin"] == "http://localhost:5173"


def test_gzip_on_large_payload(client):
    response = client.get("/api/vehicles/geojson", headers={"Accept-Encoding": "gzip"})
    assert response.status_code == 200


def test_unhandled_errors_return_json_500(client, monkeypatch):
    from app.repositories import vehicles

    def boom(*args, **kwargs):
        raise RuntimeError("unexpected")

    monkeypatch.setattr(vehicles.VehicleRepository, "kpis", boom)
    from fastapi.testclient import TestClient

    safe_client = TestClient(client.app, raise_server_exceptions=False)
    response = safe_client.get("/api/kpis")
    assert response.status_code == 500 and response.json() == {
        "detail": "Erreur interne du serveur"
    }


def test_settings_cors_list(monkeypatch):
    monkeypatch.setenv("API_CORS_ORIGINS", "http://a, http://b,")
    assert ApiSettings().cors_origin_list == ["http://a", "http://b"]


def test_as_utc_variants():
    naive = datetime(2026, 1, 1, 12, 0)
    assert as_utc(naive).tzinfo is UTC
    paris = datetime(2026, 1, 1, 13, 0, tzinfo=UTC).astimezone()
    assert as_utc(paris).tzinfo is UTC
    assert as_utc(None) is None


def test_days_between():
    start = datetime(2026, 12, 1, 23, tzinfo=UTC)
    assert days_between(start, start + timedelta(hours=2)) == ["2026-12-01", "2026-12-02"]


def test_downsample_averages_chunks():
    base = datetime(2026, 12, 1, tzinfo=UTC)
    points = [
        {
            "ingested_at": base + timedelta(minutes=i),
            "total": 10,
            "available": i,
            "critical": 1,
            "low": 1,
            "ok": 8,
            "disabled": 0,
            "reserved": 0,
            "avg_battery_pct": float(i),
            "avg_range_km": None,
            "temperature_c": 5.0,
            "precipitation_mm": 0.0,
        }
        for i in range(10)
    ]
    result = downsample(points, 5)
    assert len(result) == 5
    assert result[0]["avg_battery_pct"] == 0.5 and result[0]["avg_range_km"] is None
    assert result[0]["ingested_at"] == base
    assert downsample(points, 50) is points


@pytest.mark.parametrize("hours", [0, 24 * 31])
def test_fleet_history_hours_bounds(client, hours):
    assert client.get("/api/history/fleet", params={"hours": hours}).status_code == 422
