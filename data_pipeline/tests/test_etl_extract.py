import pytest
import requests
from etl.extract import DottClient, WeatherClient
from etl.http import SourceError, build_session, get_json
from etl_fixtures import FakeResponse

DISCOVERY = "https://gbfs.test/gbfs.json"
BIKES = "https://gbfs.test/free_bike_status.json"
TYPES = "https://gbfs.test/vehicle_types.json"


def discovery_payload(include_types=True, multilingual=True):
    feeds = [{"name": "free_bike_status", "url": BIKES}]
    if include_types:
        feeds.append({"name": "vehicle_types", "url": TYPES})
    feeds.append({"name": "broken"})
    return {"data": {"en": {"feeds": feeds}}} if multilingual else {"data": {"feeds": feeds}}


def test_build_session_mounts_retry_adapter():
    session = build_session(max_retries=2)
    adapter = session.get_adapter("https://example.com")
    assert adapter.max_retries.total == 2
    assert 503 in adapter.max_retries.status_forcelist
    assert "EFREI" in session.headers["User-Agent"]
    # Aucun adaptateur à retries pour le HTTP en clair
    assert session.get_adapter("http://example.com") is not adapter


def test_get_json_refuses_plain_http(fake_session_factory):
    session = fake_session_factory({"http://insecure.test/gbfs.json": FakeResponse({"x": 1})})
    with pytest.raises(SourceError, match="HTTPS"):
        get_json(session, "http://insecure.test/gbfs.json")


def test_get_json_errors(fake_session_factory):
    session = fake_session_factory(
        {
            "https://a": FakeResponse(status=500),
            "https://b": FakeResponse(raise_json=True),
            "https://c": FakeResponse(payload=[1, 2]),
            "https://d": requests.ConnectionError("boom"),
            "https://ok": FakeResponse(payload={"x": 1}),
        }
    )
    for url in ("https://a", "https://b", "https://c", "https://d"):
        with pytest.raises(SourceError):
            get_json(session, url)
    assert get_json(session, "https://ok") == {"x": 1}


@pytest.mark.parametrize("multilingual", [True, False])
def test_dott_fetch_vehicles_and_types(fake_session_factory, multilingual):
    session = fake_session_factory(
        {
            DISCOVERY: FakeResponse(discovery_payload(multilingual=multilingual)),
            BIKES: FakeResponse({"data": {"bikes": [{"bike_id": "b1"}]}}),
            TYPES: FakeResponse({"data": {"vehicle_types": [{"vehicle_type_id": "t"}]}}),
        }
    )
    client = DottClient(session, DISCOVERY)
    feeds = client.discover_feeds()
    assert "broken" not in feeds
    bikes, types = client.fetch()
    assert bikes == [{"bike_id": "b1"}]
    assert types == [{"vehicle_type_id": "t"}]


def test_dott_types_feed_failure_is_not_blocking(fake_session_factory):
    session = fake_session_factory(
        {
            DISCOVERY: FakeResponse(discovery_payload()),
            BIKES: FakeResponse({"data": {"bikes": []}}),
            TYPES: FakeResponse(status=503),
        }
    )
    bikes, types = DottClient(session, DISCOVERY).fetch()
    assert bikes == [] and types == []


def test_dott_types_invalid_structure(fake_session_factory):
    session = fake_session_factory(
        {
            DISCOVERY: FakeResponse(discovery_payload()),
            BIKES: FakeResponse({"data": {"bikes": []}}),
            TYPES: FakeResponse({"data": {"vehicle_types": "oops"}}),
        }
    )
    assert DottClient(session, DISCOVERY).fetch()[1] == []


def test_dott_without_types_feed(fake_session_factory):
    session = fake_session_factory(
        {
            DISCOVERY: FakeResponse(discovery_payload(include_types=False)),
            BIKES: FakeResponse({"data": {"bikes": []}}),
        }
    )
    assert DottClient(session, DISCOVERY).fetch() == ([], [])


@pytest.mark.parametrize(
    "routes",
    [
        {DISCOVERY: FakeResponse({"data": {"en": {"feeds": "invalid"}}})},
        {DISCOVERY: FakeResponse({"data": {"en": {"feeds": []}}})},
        {
            DISCOVERY: FakeResponse(discovery_payload()),
            BIKES: FakeResponse({"data": {"bikes": None}}),
        },
    ],
)
def test_dott_invalid_payloads_raise(fake_session_factory, routes):
    with pytest.raises(SourceError):
        DottClient(fake_session_factory(routes), DISCOVERY).fetch()


def test_weather_client(fake_session_factory, weather_payload):
    url = "https://meteo.test/forecast"
    session = fake_session_factory({url: FakeResponse(weather_payload)})
    payload = WeatherClient(session, url, 48.85, 2.35).fetch()
    assert payload["current"]["temperature_2m"] == 7.5
    params = session.calls[0][1]
    assert "temperature_2m" in params["current"] and params["latitude"] == 48.85


def test_weather_client_missing_current(fake_session_factory):
    url = "https://meteo.test/forecast"
    session = fake_session_factory({url: FakeResponse({"hourly": {}})})
    with pytest.raises(SourceError):
        WeatherClient(session, url, 48.85, 2.35).fetch()
