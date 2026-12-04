-- Schéma Cassandra de référence — GÉNÉRÉ par scripts/generate_schemas.py.
-- Keyspace mobility : NetworkTopologyStrategy, RF=3 sur le datacenter dc1.
-- Appliqué par le Job Kubernetes cassandra-schema (k8s/base/cassandra/schema-job.yaml).

CREATE KEYSPACE IF NOT EXISTS mobility WITH replication = {'class': 'NetworkTopologyStrategy', 'dc1': 3} AND durable_writes = true;

CREATE TABLE IF NOT EXISTS mobility.vehicle_history (vehicle_id text, ingested_at timestamp, lat double, lon double, battery_pct double, range_km double, is_disabled boolean, is_reserved boolean, is_available boolean, battery_level text, status text, run_id text, PRIMARY KEY ((vehicle_id), ingested_at)) WITH CLUSTERING ORDER BY (ingested_at DESC) AND compaction = {'class': 'TimeWindowCompactionStrategy', 'compaction_window_unit': 'HOURS', 'compaction_window_size': 6};

CREATE TABLE IF NOT EXISTS mobility.fleet_stats_by_day (day text, ingested_at timestamp, run_id text, total int, available int, disabled int, reserved int, critical int, low int, ok int, avg_battery_pct double, avg_range_km double, temperature_c double, precipitation_mm double, PRIMARY KEY ((day), ingested_at)) WITH CLUSTERING ORDER BY (ingested_at DESC);

CREATE TABLE IF NOT EXISTS mobility.consistency_probe (scenario text, key text, value text, written_at timestamp, PRIMARY KEY ((scenario), key)) WITH speculative_retry = 'NONE';
