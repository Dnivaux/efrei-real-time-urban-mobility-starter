-- Schéma PostgreSQL de référence — GÉNÉRÉ par scripts/generate_schemas.py.
-- Appliqué automatiquement par l'ETL et l'API au démarrage (metadata.create_all).

CREATE TABLE fleet_stats_snapshots (
    run_id VARCHAR(36) NOT NULL,
    ingested_at TIMESTAMP WITH TIME ZONE NOT NULL,
    total INTEGER NOT NULL,
    available INTEGER NOT NULL,
    disabled INTEGER NOT NULL,
    reserved INTEGER NOT NULL,
    critical INTEGER NOT NULL,
    low INTEGER NOT NULL,
    ok INTEGER NOT NULL,
    avg_battery_pct FLOAT,
    avg_range_km FLOAT,
    temperature_c FLOAT,
    precipitation_mm FLOAT,
    PRIMARY KEY (run_id)
);
CREATE INDEX ix_fleet_stats_snapshots_ingested_at ON fleet_stats_snapshots (ingested_at);

CREATE TABLE geofencing_zones (
    zone_id VARCHAR(32) NOT NULL,
    name VARCHAR(128),
    category VARCHAR(16) NOT NULL,
    max_speed_kph FLOAT,
    ride_allowed BOOLEAN NOT NULL,
    ride_through_allowed BOOLEAN NOT NULL,
    station_parking BOOLEAN NOT NULL,
    geometry JSON NOT NULL,
    refreshed_at TIMESTAMP WITH TIME ZONE NOT NULL,
    PRIMARY KEY (zone_id)
);
CREATE INDEX ix_geofencing_zones_category ON geofencing_zones (category);

CREATE TABLE ingestion_runs (
    run_id VARCHAR(36) NOT NULL,
    started_at TIMESTAMP WITH TIME ZONE NOT NULL,
    finished_at TIMESTAMP WITH TIME ZONE,
    status VARCHAR(16) NOT NULL,
    vehicles_raw INTEGER,
    vehicles_valid INTEGER,
    vehicles_rejected INTEGER,
    quality JSON,
    cassandra_written BOOLEAN,
    error_message TEXT,
    PRIMARY KEY (run_id)
);
CREATE INDEX ix_ingestion_runs_started_at ON ingestion_runs (started_at);

CREATE TABLE parking_stations (
    station_id VARCHAR(64) NOT NULL,
    name VARCHAR(128),
    lat FLOAT NOT NULL,
    lon FLOAT NOT NULL,
    capacity INTEGER,
    is_virtual BOOLEAN NOT NULL,
    refreshed_at TIMESTAMP WITH TIME ZONE NOT NULL,
    PRIMARY KEY (station_id)
);

CREATE TABLE pricing_plans (
    plan_id VARCHAR(64) NOT NULL,
    name VARCHAR(128),
    currency VARCHAR(3) NOT NULL,
    unlock_price FLOAT NOT NULL,
    per_minute_price FLOAT,
    description TEXT,
    vehicle_type_ids JSON NOT NULL,
    refreshed_at TIMESTAMP WITH TIME ZONE NOT NULL,
    PRIMARY KEY (plan_id)
);

CREATE TABLE vehicle_types (
    vehicle_type_id VARCHAR(64) NOT NULL,
    form_factor VARCHAR(32),
    propulsion_type VARCHAR(32),
    max_range_km FLOAT,
    updated_at TIMESTAMP WITH TIME ZONE NOT NULL,
    PRIMARY KEY (vehicle_type_id)
);

CREATE TABLE weather_observations (
    observed_at TIMESTAMP WITH TIME ZONE NOT NULL,
    temperature_c FLOAT,
    humidity_pct FLOAT,
    precipitation_mm FLOAT,
    wind_speed_kmh FLOAT,
    ingested_at TIMESTAMP WITH TIME ZONE NOT NULL,
    PRIMARY KEY (observed_at)
);

CREATE TABLE vehicles_current (
    vehicle_id VARCHAR(64) NOT NULL,
    vehicle_type_id VARCHAR(64),
    lat FLOAT NOT NULL,
    lon FLOAT NOT NULL,
    battery_pct FLOAT,
    range_km FLOAT,
    is_disabled BOOLEAN NOT NULL,
    is_reserved BOOLEAN NOT NULL,
    is_available BOOLEAN NOT NULL,
    battery_level VARCHAR(16) NOT NULL,
    status VARCHAR(16) NOT NULL,
    is_stale BOOLEAN NOT NULL,
    last_reported TIMESTAMP WITH TIME ZONE,
    ingested_at TIMESTAMP WITH TIME ZONE NOT NULL,
    run_id VARCHAR(36) NOT NULL,
    PRIMARY KEY (vehicle_id),
    FOREIGN KEY(vehicle_type_id) REFERENCES vehicle_types (vehicle_type_id) ON DELETE SET NULL
);
CREATE INDEX ix_vehicles_current_battery ON vehicles_current (battery_pct);
CREATE INDEX ix_vehicles_current_level ON vehicles_current (battery_level);
CREATE INDEX ix_vehicles_current_status ON vehicles_current (status);
