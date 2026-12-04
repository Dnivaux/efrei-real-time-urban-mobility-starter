"""Modèles de réponse (contrat OpenAPI)."""

from __future__ import annotations

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, Field


class HealthResponse(BaseModel):
    status: Literal["ok", "degraded", "down"]
    version: str
    uptime_seconds: float
    checks: dict[str, str] = Field(default_factory=dict)


class Vehicle(BaseModel):
    vehicle_id: str
    vehicle_type_id: str | None
    lat: float
    lon: float
    battery_pct: float | None
    range_km: float | None
    is_disabled: bool
    is_reserved: bool
    is_available: bool
    battery_level: str
    status: str
    is_stale: bool
    last_reported: datetime | None
    ingested_at: datetime


class VehiclePage(BaseModel):
    total: int
    limit: int
    offset: int
    items: list[Vehicle]


class GeoJSONFeatureCollection(BaseModel):
    type: Literal["FeatureCollection"] = "FeatureCollection"
    features: list[dict[str, Any]]
    count: int
    ingested_at: datetime | None


class ReferenceFeatureCollection(BaseModel):
    """Référentiel GBFS au format GeoJSON (places de stationnement ou zones)."""

    type: Literal["FeatureCollection"] = "FeatureCollection"
    features: list[dict[str, Any]]
    count: int
    refreshed_at: datetime | None


class ZoneCategorySummary(BaseModel):
    category: str
    label: str
    count: int


class PricingPlan(BaseModel):
    plan_id: str
    name: str | None
    currency: str
    unlock_price: float
    per_minute_price: float | None
    description: str | None
    vehicle_type_ids: list[str]
    refreshed_at: datetime | None


class Kpis(BaseModel):
    total_vehicles: int
    available_vehicles: int
    average_battery_pct: float | None
    critical_vehicles: int
    low_vehicles: int
    disabled_vehicles: int
    reserved_vehicles: int
    average_range_km: float | None
    availability_rate_pct: float | None
    last_ingestion_at: datetime | None
    data_age_seconds: float | None


class Bucket(BaseModel):
    label: str
    min: float
    max: float
    count: int
    level: str | None = None


class Distribution(BaseModel):
    unit: str
    buckets: list[Bucket]
    total: int


class CountItem(BaseModel):
    key: str
    label: str
    count: int


class FleetPoint(BaseModel):
    ingested_at: datetime
    total: int
    available: int
    critical: int
    low: int
    ok: int
    disabled: int
    reserved: int
    avg_battery_pct: float | None
    avg_range_km: float | None
    temperature_c: float | None
    precipitation_mm: float | None


class FleetHistory(BaseModel):
    source: Literal["cassandra", "postgres"]
    start: datetime
    end: datetime
    points: list[FleetPoint]


class VehicleHistoryPoint(BaseModel):
    ingested_at: datetime
    battery_pct: float | None
    range_km: float | None
    lat: float | None
    lon: float | None
    status: str | None


class VehicleHistory(BaseModel):
    vehicle_id: str
    source: Literal["cassandra"] = "cassandra"
    points: list[VehicleHistoryPoint]


class WeatherObservation(BaseModel):
    observed_at: datetime
    temperature_c: float | None
    humidity_pct: float | None
    precipitation_mm: float | None
    wind_speed_kmh: float | None


class VehicleType(BaseModel):
    vehicle_type_id: str
    form_factor: str | None
    propulsion_type: str | None
    max_range_km: float | None
    count: int = 0


class IngestionRun(BaseModel):
    run_id: str
    started_at: datetime
    finished_at: datetime | None
    status: str
    vehicles_raw: int | None
    vehicles_valid: int | None
    vehicles_rejected: int | None
    quality: dict[str, Any] | None
    cassandra_written: bool | None
    error_message: str | None


class Meta(BaseModel):
    version: str
    environment: str
    refresh_interval_seconds: int
    thresholds: dict[str, float]
    battery_levels: dict[str, str]
    availability_rule: str
    sources: list[dict[str, str]]


class ErrorResponse(BaseModel):
    detail: str
