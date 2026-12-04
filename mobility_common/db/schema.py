"""Schéma relationnel PostgreSQL (source de vérité, créé de façon idempotente).

- vehicle_types        : référentiel des types de véhicules (flux GBFS vehicle_types)
- vehicles_current     : dernier état connu de chaque véhicule (remplacé à chaque snapshot)
- fleet_stats_snapshots: agrégats par snapshot (repli si Cassandra est indisponible)
- weather_observations : observations météo horodatées
- ingestion_runs       : journal des exécutions ETL (traçabilité, qualité des données)
- parking_stations     : places de stationnement Dott (flux GBFS station_information)
- geofencing_zones     : zones réglementées (vitesse max., circulation / stationnement interdits)
- pricing_plans        : grilles tarifaires (flux GBFS system_pricing_plans)
"""

from __future__ import annotations

from sqlalchemy import (
    JSON,
    Boolean,
    Column,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    MetaData,
    String,
    Table,
    Text,
)

metadata = MetaData()

vehicle_types = Table(
    "vehicle_types",
    metadata,
    Column("vehicle_type_id", String(64), primary_key=True),
    Column("form_factor", String(32)),
    Column("propulsion_type", String(32)),
    Column("max_range_km", Float),
    Column("updated_at", DateTime(timezone=True), nullable=False),
)

vehicles_current = Table(
    "vehicles_current",
    metadata,
    Column("vehicle_id", String(64), primary_key=True),
    Column(
        "vehicle_type_id",
        String(64),
        ForeignKey("vehicle_types.vehicle_type_id", ondelete="SET NULL"),
        nullable=True,
    ),
    Column("lat", Float, nullable=False),
    Column("lon", Float, nullable=False),
    Column("battery_pct", Float),
    Column("range_km", Float),
    Column("is_disabled", Boolean, nullable=False, default=False),
    Column("is_reserved", Boolean, nullable=False, default=False),
    Column("is_available", Boolean, nullable=False, default=True),
    Column("battery_level", String(16), nullable=False),
    Column("status", String(16), nullable=False),
    Column("is_stale", Boolean, nullable=False, default=False),
    Column("last_reported", DateTime(timezone=True)),
    Column("ingested_at", DateTime(timezone=True), nullable=False),
    Column("run_id", String(36), nullable=False),
    Index("ix_vehicles_current_battery", "battery_pct"),
    Index("ix_vehicles_current_level", "battery_level"),
    Index("ix_vehicles_current_status", "status"),
)

fleet_stats_snapshots = Table(
    "fleet_stats_snapshots",
    metadata,
    Column("run_id", String(36), primary_key=True),
    Column("ingested_at", DateTime(timezone=True), nullable=False, index=True),
    Column("total", Integer, nullable=False),
    Column("available", Integer, nullable=False),
    Column("disabled", Integer, nullable=False),
    Column("reserved", Integer, nullable=False),
    Column("critical", Integer, nullable=False),
    Column("low", Integer, nullable=False),
    Column("ok", Integer, nullable=False),
    Column("avg_battery_pct", Float),
    Column("avg_range_km", Float),
    Column("temperature_c", Float),
    Column("precipitation_mm", Float),
)

weather_observations = Table(
    "weather_observations",
    metadata,
    Column("observed_at", DateTime(timezone=True), primary_key=True),
    Column("temperature_c", Float),
    Column("humidity_pct", Float),
    Column("precipitation_mm", Float),
    Column("wind_speed_kmh", Float),
    Column("ingested_at", DateTime(timezone=True), nullable=False),
)

ingestion_runs = Table(
    "ingestion_runs",
    metadata,
    Column("run_id", String(36), primary_key=True),
    Column("started_at", DateTime(timezone=True), nullable=False, index=True),
    Column("finished_at", DateTime(timezone=True)),
    Column("status", String(16), nullable=False),
    Column("vehicles_raw", Integer),
    Column("vehicles_valid", Integer),
    Column("vehicles_rejected", Integer),
    Column("quality", JSON),
    Column("cassandra_written", Boolean, default=False),
    Column("error_message", Text),
)

parking_stations = Table(
    "parking_stations",
    metadata,
    Column("station_id", String(64), primary_key=True),
    Column("name", String(128)),
    Column("lat", Float, nullable=False),
    Column("lon", Float, nullable=False),
    Column("capacity", Integer),
    Column("is_virtual", Boolean, nullable=False, default=True),
    Column("refreshed_at", DateTime(timezone=True), nullable=False),
)

geofencing_zones = Table(
    "geofencing_zones",
    metadata,
    Column("zone_id", String(32), primary_key=True),
    Column("name", String(128)),
    #: no_ride | station_only | slow | reduced | standard (voir mobility_common.rules)
    Column("category", String(16), nullable=False, index=True),
    Column("max_speed_kph", Float),
    Column("ride_allowed", Boolean, nullable=False),
    Column("ride_through_allowed", Boolean, nullable=False),
    Column("station_parking", Boolean, nullable=False, default=False),
    Column("geometry", JSON, nullable=False),
    Column("refreshed_at", DateTime(timezone=True), nullable=False),
)

pricing_plans = Table(
    "pricing_plans",
    metadata,
    Column("plan_id", String(64), primary_key=True),
    Column("name", String(128)),
    Column("currency", String(3), nullable=False),
    Column("unlock_price", Float, nullable=False),
    Column("per_minute_price", Float),
    Column("description", Text),
    Column("vehicle_type_ids", JSON, nullable=False),
    Column("refreshed_at", DateTime(timezone=True), nullable=False),
)
