from __future__ import annotations

from datetime import UTC, datetime

NOW = datetime(2026, 12, 4, 10, 0, 0, tzinfo=UTC)
NOW_TS = int(NOW.timestamp())


def make_bike(i: int, **overrides):
    bike = {
        "bike_id": f"bike-{i:03d}",
        "vehicle_type_id": "dott_bicycle",
        "lat": 48.85 + i * 0.001,
        "lon": 2.35 + i * 0.001,
        "current_fuel_percent": 0.5,
        "current_range_meters": 40000,
        "is_disabled": False,
        "is_reserved": False,
        "last_reported": NOW_TS - 60,
    }
    bike.update(overrides)
    return bike


class FakeResponse:
    def __init__(self, payload=None, status=200, raise_json=False):
        self.payload = payload
        self.status_code = status
        self.raise_json = raise_json

    def raise_for_status(self):
        import requests

        if self.status_code >= 400:
            raise requests.HTTPError(f"HTTP {self.status_code}")

    def json(self):
        if self.raise_json:
            raise ValueError("not json")
        return self.payload


class FakeSession:
    """Session requests factice : associe une URL à une réponse."""

    def __init__(self, routes):
        self.routes = routes
        self.calls = []

    def get(self, url, params=None, timeout=None):
        self.calls.append((url, params))
        response = self.routes.get(url)
        if isinstance(response, Exception):
            raise response
        if response is None:
            return FakeResponse(status=404)
        return response
