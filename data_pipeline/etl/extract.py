"""Extraction : clients Dott GBFS et Open-Meteo (adaptés du starter kit)."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

import requests

from etl.http import SourceError, get_json

WEATHER_CURRENT_FIELDS = (
    "temperature_2m",
    "relative_humidity_2m",
    "precipitation",
    "wind_speed_10m",
)


@dataclass
class DottClient:
    session: requests.Session
    discovery_url: str
    timeout: float = 20

    def discover_feeds(self) -> dict[str, str]:
        """Retourne {nom_flux: url}, en gérant la structure multilingue GBFS."""
        payload = get_json(self.session, self.discovery_url, timeout=self.timeout)
        data = payload.get("data", {})
        feeds = data.get("feeds") if isinstance(data, dict) else None
        if feeds is None and isinstance(data, dict):
            for language_payload in data.values():
                if isinstance(language_payload, dict) and "feeds" in language_payload:
                    feeds = language_payload["feeds"]
                    break
        if not isinstance(feeds, list):
            raise SourceError("Aucun tableau 'feeds' dans le flux de découverte GBFS")
        return {
            str(feed["name"]): str(feed["url"])
            for feed in feeds
            if isinstance(feed, dict) and feed.get("name") and feed.get("url")
        }

    def _feed(self, feeds: dict[str, str], name: str) -> dict[str, Any]:
        if name not in feeds:
            raise SourceError(f"Flux GBFS '{name}' introuvable ({', '.join(sorted(feeds))})")
        return get_json(self.session, feeds[name], timeout=self.timeout)

    def fetch(self) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
        """Retourne (véhicules, types de véhicules). Les types sont optionnels."""
        feeds = self.discover_feeds()
        bikes_payload = self._feed(feeds, "free_bike_status")
        bikes = bikes_payload.get("data", {}).get("bikes")
        if not isinstance(bikes, list):
            raise SourceError("Champ data.bikes absent ou invalide dans free_bike_status")
        vehicle_types: list[dict[str, Any]] = []
        if "vehicle_types" in feeds:
            try:
                types_payload = self._feed(feeds, "vehicle_types")
                candidate = types_payload.get("data", {}).get("vehicle_types", [])
                vehicle_types = candidate if isinstance(candidate, list) else []
            except SourceError:
                vehicle_types = []  # référentiel non bloquant
        return bikes, vehicle_types

    def fetch_reference(self) -> ReferenceData:
        return fetch_reference(self)


@dataclass
class ReferenceData:
    """Référentiels GBFS peu volatils ; `None` = flux absent ou en erreur (on garde l'existant)."""

    stations: list[dict[str, Any]] | None = None
    zones: list[dict[str, Any]] | None = None
    pricing_plans: list[dict[str, Any]] | None = None
    vehicle_types: list[dict[str, Any]] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)


def _list_at(payload: dict[str, Any], *path: str) -> list[dict[str, Any]]:
    node: Any = payload
    for key in path:
        node = node.get(key) if isinstance(node, dict) else None
    if not isinstance(node, list):
        raise SourceError(f"Champ {'.'.join(path)} absent ou invalide")
    return [item for item in node if isinstance(item, dict)]


#: flux GBFS -> (attribut de ReferenceData, chemin de la liste dans le JSON)
REFERENCE_FEEDS: dict[str, tuple[str, tuple[str, ...]]] = {
    "station_information": ("stations", ("data", "stations")),
    "geofencing_zones": ("zones", ("data", "geofencing_zones", "features")),
    "system_pricing_plans": ("pricing_plans", ("data", "plans")),
    "vehicle_types": ("vehicle_types", ("data", "vehicle_types")),
}


def fetch_reference(client: DottClient) -> ReferenceData:
    """Récupère stations, zones et tarifs ; chaque flux est indépendant et non bloquant."""
    result = ReferenceData()
    try:
        feeds = client.discover_feeds()
    except SourceError as exc:
        result.errors.append(f"Référentiels Dott indisponibles : {exc}")
        return result
    for feed, (attribute, path) in REFERENCE_FEEDS.items():
        if feed not in feeds:
            continue
        try:
            setattr(result, attribute, _list_at(client._feed(feeds, feed), *path))
        except SourceError as exc:
            result.errors.append(f"Flux {feed} : {exc}")
    return result


@dataclass
class WeatherClient:
    session: requests.Session
    url: str
    latitude: float
    longitude: float
    timeout: float = 20

    def fetch(self) -> dict[str, Any]:
        params = {
            "latitude": self.latitude,
            "longitude": self.longitude,
            "current": ",".join(WEATHER_CURRENT_FIELDS),
            "timezone": "UTC",
            "wind_speed_unit": "kmh",
        }
        payload = get_json(self.session, self.url, params=params, timeout=self.timeout)
        if not isinstance(payload.get("current"), dict):
            raise SourceError("Champ 'current' absent de la réponse Open-Meteo")
        return payload
