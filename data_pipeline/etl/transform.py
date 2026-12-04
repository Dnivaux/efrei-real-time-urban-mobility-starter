"""Transformation : nettoyage, validation et normalisation avec Pandas.

Règles appliquées (documentées dans docs/data-pipeline.md) :
1. identifiant obligatoire ; doublons supprimés (on garde la remontée la plus récente) ;
2. coordonnées numériques et situées dans l'emprise Île-de-France élargie ;
3. batterie : `current_fuel_percent` ∈ [0, 1] -> x100 ; ∈ ]1, 100] -> déjà en % ; sinon nulle ;
4. autonomie : `current_range_meters` / 1000 -> km ; valeurs négatives -> nulles ;
5. `last_reported` (epoch s) -> datetime UTC ; valeurs futures (> +1 h) -> nulles ;
6. booléens normalisés (true/false, 0/1, "true"/"false") ; absents -> false ;
7. colonnes dérivées : niveau de batterie, statut, disponibilité, fraîcheur.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import asdict, dataclass, field
from datetime import UTC, datetime, timedelta
from typing import Any

import numpy as np
import pandas as pd

from mobility_common.rules import (
    BatteryLevel,
    VehicleStatus,
    ZoneCategory,
    battery_level,
    vehicle_status,
    zone_category,
)

# Emprise géographique acceptée (Paris + petite couronne, avec marge).
LAT_RANGE = (48.60, 49.10)
LON_RANGE = (1.90, 2.80)

VEHICLE_COLUMNS = [
    "vehicle_id",
    "vehicle_type_id",
    "lat",
    "lon",
    "battery_pct",
    "range_km",
    "is_disabled",
    "is_reserved",
    "is_available",
    "battery_level",
    "status",
    "is_stale",
    "last_reported",
]


@dataclass
class QualityReport:
    raw_count: int = 0
    valid_count: int = 0
    missing_id: int = 0
    invalid_coordinates: int = 0
    duplicates: int = 0
    invalid_battery: int = 0
    invalid_range: int = 0
    invalid_timestamp: int = 0
    stale: int = 0
    rejected_by_reason: dict[str, int] = field(default_factory=dict)

    @property
    def rejected_count(self) -> int:
        return self.raw_count - self.valid_count

    def to_dict(self) -> dict[str, Any]:
        data = asdict(self)
        data["rejected_count"] = self.rejected_count
        return data


@dataclass
class FleetStats:
    total: int
    available: int
    disabled: int
    reserved: int
    critical: int
    low: int
    ok: int
    avg_battery_pct: float | None
    avg_range_km: float | None


def _to_bool(series: pd.Series) -> pd.Series:
    mapping = {"true": True, "1": True, "yes": True, "false": False, "0": False, "no": False}

    def convert(value: Any) -> bool:
        if isinstance(value, bool | np.bool_):
            return bool(value)
        if isinstance(value, int | float) and not pd.isna(value):
            return bool(value)
        if isinstance(value, str):
            return mapping.get(value.strip().lower(), False)
        return False

    return series.map(convert).astype(bool)


def normalize_battery(series: pd.Series) -> pd.Series:
    values = pd.to_numeric(series, errors="coerce")
    pct = pd.Series(np.nan, index=values.index, dtype="float64")
    fraction = values.between(0, 1, inclusive="both")
    percent = (values > 1) & (values <= 100)
    pct[fraction] = values[fraction] * 100
    pct[percent] = values[percent]
    return pct.round(1)


def normalize_range_km(series: pd.Series) -> pd.Series:
    meters = pd.to_numeric(series, errors="coerce")
    meters = meters.where(meters >= 0)
    return (meters / 1000).round(2)


def transform_vehicles(
    raw: list[dict[str, Any]],
    *,
    now: datetime | None = None,
    stale_after: timedelta = timedelta(hours=1),
) -> tuple[pd.DataFrame, QualityReport]:
    now = now or datetime.now(UTC)
    report = QualityReport(raw_count=len(raw))
    if not raw:
        return pd.DataFrame(columns=VEHICLE_COLUMNS), report

    df = pd.DataFrame.from_records([r for r in raw if isinstance(r, dict)])
    for column in (
        "bike_id",
        "vehicle_type_id",
        "lat",
        "lon",
        "current_fuel_percent",
        "current_range_meters",
        "is_disabled",
        "is_reserved",
        "last_reported",
    ):
        if column not in df.columns:
            df[column] = None

    # 1. Identifiant obligatoire
    df["vehicle_id"] = df["bike_id"].astype("string").str.strip()
    missing_id = df["vehicle_id"].isna() | (df["vehicle_id"] == "")
    report.missing_id = int(missing_id.sum())
    df = df[~missing_id].copy()

    # 2. Coordonnées
    df["lat"] = pd.to_numeric(df["lat"], errors="coerce")
    df["lon"] = pd.to_numeric(df["lon"], errors="coerce")
    valid_coords = df["lat"].between(*LAT_RANGE) & df["lon"].between(*LON_RANGE)
    report.invalid_coordinates = int((~valid_coords).sum())
    df = df[valid_coords].copy()

    # 5. Dates (avant dédoublonnage pour garder la plus récente)
    ts = pd.to_numeric(df["last_reported"], errors="coerce")
    last_reported = pd.to_datetime(ts, unit="s", utc=True, errors="coerce")
    future = last_reported > pd.Timestamp(now + timedelta(hours=1))
    last_reported = last_reported.mask(future)
    report.invalid_timestamp = int(last_reported.isna().sum())
    df["last_reported"] = last_reported

    # 1bis. Doublons
    before = len(df)
    df = df.sort_values("last_reported", na_position="first").drop_duplicates(
        "vehicle_id", keep="last"
    )
    report.duplicates = before - len(df)

    # 3-4. Normalisation des unités
    df["battery_pct"] = normalize_battery(df["current_fuel_percent"])
    report.invalid_battery = int(
        (df["battery_pct"].isna() & df["current_fuel_percent"].notna()).sum()
    )
    df["range_km"] = normalize_range_km(df["current_range_meters"])
    report.invalid_range = int((df["range_km"].isna() & df["current_range_meters"].notna()).sum())

    # 6. Booléens
    df["is_disabled"] = _to_bool(df["is_disabled"])
    df["is_reserved"] = _to_bool(df["is_reserved"])

    # 7. Colonnes dérivées
    df["is_available"] = ~df["is_disabled"] & ~df["is_reserved"]
    df["battery_level"] = [
        battery_level(None if pd.isna(v) else float(v)).value for v in df["battery_pct"]
    ]
    df["status"] = [
        vehicle_status(bool(d), bool(r)).value
        for d, r in zip(df["is_disabled"], df["is_reserved"], strict=True)
    ]
    df["is_stale"] = df["last_reported"].isna() | (
        df["last_reported"] < pd.Timestamp(now - stale_after)
    )
    report.stale = int(df["is_stale"].sum())
    df["vehicle_type_id"] = df["vehicle_type_id"].astype("string").fillna("unknown")

    df = df[VEHICLE_COLUMNS].reset_index(drop=True)
    report.valid_count = len(df)
    report.rejected_by_reason = {
        "missing_id": report.missing_id,
        "invalid_coordinates": report.invalid_coordinates,
        "duplicates": report.duplicates,
    }
    return df, report


def transform_vehicle_types(raw: list[dict[str, Any]]) -> list[dict[str, Any]]:
    result = []
    for item in raw:
        if not isinstance(item, dict) or not item.get("vehicle_type_id"):
            continue
        max_range = pd.to_numeric(item.get("max_range_meters"), errors="coerce")
        result.append(
            {
                "vehicle_type_id": str(item["vehicle_type_id"]),
                "form_factor": item.get("form_factor"),
                "propulsion_type": item.get("propulsion_type"),
                "max_range_km": None if pd.isna(max_range) else round(float(max_range) / 1000, 2),
            }
        )
    return result


def transform_weather(payload: dict[str, Any]) -> dict[str, Any] | None:
    current = payload.get("current") or {}
    observed = pd.to_datetime(current.get("time"), utc=True, errors="coerce")
    if pd.isna(observed):
        return None

    def num(key: str) -> float | None:
        value = pd.to_numeric(current.get(key), errors="coerce")
        return None if pd.isna(value) else float(value)

    humidity = num("relative_humidity_2m")
    if humidity is not None and not 0 <= humidity <= 100:
        humidity = None
    precipitation = num("precipitation")
    if precipitation is not None and precipitation < 0:
        precipitation = None
    return {
        "observed_at": observed.to_pydatetime(),
        "temperature_c": num("temperature_2m"),
        "humidity_pct": humidity,
        "precipitation_mm": precipitation,
        "wind_speed_kmh": num("wind_speed_10m"),
    }


def compute_fleet_stats(df: pd.DataFrame) -> FleetStats:
    levels = df["battery_level"].value_counts() if len(df) else pd.Series(dtype=int)

    def mean(column: str) -> float | None:
        value = df[column].mean() if len(df) else np.nan
        return None if pd.isna(value) else round(float(value), 2)

    return FleetStats(
        total=len(df),
        available=int(df["is_available"].sum()) if len(df) else 0,
        disabled=int((df["status"] == VehicleStatus.DISABLED.value).sum()) if len(df) else 0,
        reserved=int((df["status"] == VehicleStatus.RESERVED.value).sum()) if len(df) else 0,
        critical=int(levels.get(BatteryLevel.CRITICAL.value, 0)),
        low=int(levels.get(BatteryLevel.LOW.value, 0)),
        ok=int(levels.get(BatteryLevel.OK.value, 0)),
        avg_battery_pct=mean("battery_pct"),
        avg_range_km=mean("range_km"),
    )


def _number(value: Any) -> float | None:
    number = pd.to_numeric(value, errors="coerce")
    return None if pd.isna(number) else float(number)


def _in_bounds(lat: float, lon: float) -> bool:
    return LAT_RANGE[0] <= lat <= LAT_RANGE[1] and LON_RANGE[0] <= lon <= LON_RANGE[1]


def transform_stations(raw: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Places de stationnement (GBFS station_information).

    Identifiant et coordonnées valides obligatoires, doublons supprimés ; la capacité est
    `capacity` si présent, sinon la somme de `vehicle_capacity` (capacité par type).
    """
    stations: dict[str, dict[str, Any]] = {}
    for item in raw:
        station_id = str(item.get("station_id") or "").strip()
        lat, lon = _number(item.get("lat")), _number(item.get("lon"))
        if not station_id or lat is None or lon is None or not _in_bounds(lat, lon):
            continue
        capacity = _number(item.get("capacity"))
        by_type = item.get("vehicle_capacity")
        if capacity is None and isinstance(by_type, dict):
            values = [v for v in (_number(x) for x in by_type.values()) if v is not None]
            capacity = sum(values) if values else None
        stations[station_id] = {
            "station_id": station_id,
            "name": (str(item["name"])[:128] if item.get("name") else None),
            "lat": round(lat, 6),
            "lon": round(lon, 6),
            "capacity": None if capacity is None or capacity < 0 else int(capacity),
            "is_virtual": bool(item.get("is_virtual_station", False)),
        }
    return list(stations.values())


def _zone_rule(rules: Any) -> dict[str, Any]:
    """Fusionne les règles d'une zone en gardant la plus contraignante."""
    merged: dict[str, Any] = {
        "ride_allowed": True,
        "ride_through_allowed": True,
        "station_parking": False,
        "max_speed_kph": None,
    }
    for rule in rules if isinstance(rules, list) else []:
        if not isinstance(rule, dict):
            continue
        merged["ride_allowed"] &= rule.get("ride_allowed", True) is not False
        merged["ride_through_allowed"] &= rule.get("ride_through_allowed", True) is not False
        merged["station_parking"] |= rule.get("station_parking") is True
        speed = _number(rule.get("maximum_speed_kph"))
        if speed is not None and speed > 0:
            current = merged["max_speed_kph"]
            merged["max_speed_kph"] = speed if current is None else min(current, speed)
    return merged


#: Ordre de sévérité des catégories (0 = la plus contraignante).
_RESTRICTION = {category: rank for rank, category in enumerate(ZoneCategory)}


def transform_zones(raw: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Zones réglementées (GBFS geofencing_zones, features GeoJSON).

    Seuls les (Multi)Polygon sont conservés ; l'identifiant est une empreinte stable de la
    géométrie (le flux n'en fournit pas) et la catégorie suit `mobility_common.rules`.
    """
    zones: dict[str, dict[str, Any]] = {}
    for feature in raw:
        geometry = feature.get("geometry")
        if not isinstance(geometry, dict) or geometry.get("type") not in {
            "Polygon",
            "MultiPolygon",
        }:
            continue
        if not geometry.get("coordinates"):
            continue
        properties = feature.get("properties") or {}
        rule = _zone_rule(properties.get("rules"))
        fingerprint = json.dumps(geometry, sort_keys=True, separators=(",", ":"))
        zone_id = hashlib.sha1(fingerprint.encode(), usedforsecurity=False).hexdigest()[:16]
        category = zone_category(
            rule["ride_allowed"], rule["ride_through_allowed"], rule["max_speed_kph"]
        )
        previous = zones.get(zone_id)
        if previous is not None and _RESTRICTION[previous["category"]] <= _RESTRICTION[category]:
            continue  # même géométrie : on garde la règle la plus contraignante
        zones[zone_id] = {
            "zone_id": zone_id,
            "name": (str(properties["name"])[:128] if properties.get("name") else None),
            "category": category.value,
            **rule,
            "geometry": {"type": geometry["type"], "coordinates": geometry["coordinates"]},
        }
    return list(zones.values())


def transform_pricing_plans(
    raw: list[dict[str, Any]], vehicle_types: list[dict[str, Any]] | None = None
) -> list[dict[str, Any]]:
    """Grilles tarifaires (GBFS system_pricing_plans), reliées aux types de véhicules."""
    types_by_plan: dict[str, list[str]] = {}
    for vehicle_type in vehicle_types or []:
        type_id = vehicle_type.get("vehicle_type_id")
        for plan_id in (vehicle_type.get("pricing_plan_ids") or []) if type_id else []:
            types_by_plan.setdefault(str(plan_id), []).append(str(type_id))
    plans = []
    for item in raw:
        plan_id = str(item.get("plan_id") or "").strip()
        price = _number(item.get("price"))
        currency = str(item.get("currency") or "").upper()
        if not plan_id or price is None or price < 0 or len(currency) != 3:
            continue
        per_minute = None
        for segment in item.get("per_min_pricing") or []:
            rate = _number(segment.get("rate")) if isinstance(segment, dict) else None
            if rate is not None and rate >= 0:
                per_minute = rate
                break
        plans.append(
            {
                "plan_id": plan_id,
                "name": (str(item["name"])[:128] if item.get("name") else None),
                "currency": currency,
                "unlock_price": price,
                "per_minute_price": per_minute,
                "description": item.get("description"),
                "vehicle_type_ids": sorted(types_by_plan.get(plan_id, [])),
            }
        )
    return plans


def dataframe_to_records(df: pd.DataFrame) -> list[dict[str, Any]]:
    """Convertit le DataFrame en dictionnaires Python natifs (None au lieu de NaN/NaT)."""
    records = []
    for row in df.to_dict(orient="records"):
        clean: dict[str, Any] = {}
        for key, value in row.items():
            if value is None or (not isinstance(value, str) and pd.isna(value)):
                clean[key] = None
            elif isinstance(value, pd.Timestamp):
                clean[key] = value.to_pydatetime()
            elif isinstance(value, np.bool_):
                clean[key] = bool(value)
            elif isinstance(value, np.integer):
                clean[key] = int(value)
            elif isinstance(value, np.floating):
                clean[key] = float(value)
            else:
                clean[key] = value
        records.append(clean)
    return records
