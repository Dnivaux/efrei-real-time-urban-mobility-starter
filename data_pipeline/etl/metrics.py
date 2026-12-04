"""Métriques Prometheus exposées par l'ETL (port ETL_METRICS_PORT, chemin /metrics)."""

from __future__ import annotations

from prometheus_client import Counter, Gauge, Histogram

RUNS = Counter("etl_runs_total", "Exécutions du pipeline ETL", ["status"])
RUN_DURATION = Histogram(
    "etl_run_duration_seconds",
    "Durée d'une exécution complète",
    buckets=(1, 2, 5, 10, 20, 30, 60, 120, 300),
)
LAST_SUCCESS = Gauge(
    "etl_last_success_timestamp_seconds", "Horodatage (epoch) du dernier snapshot réussi"
)
SOURCE_UP = Gauge("etl_source_up", "Disponibilité des sources externes (1/0)", ["source"])
VEHICLES_INGESTED = Gauge("etl_vehicles_ingested", "Véhicules valides du dernier snapshot")
VEHICLES_REJECTED = Gauge(
    "etl_vehicles_rejected", "Enregistrements rejetés au dernier snapshot", ["reason"]
)
FLEET = Gauge("etl_fleet_vehicles", "Répartition de la flotte au dernier snapshot", ["state"])
AVG_BATTERY = Gauge("etl_fleet_avg_battery_pct", "Batterie moyenne de la flotte (%)")
STORAGE_WRITE_ERRORS = Counter(
    "etl_storage_write_errors_total", "Erreurs d'écriture par stockage", ["storage"]
)
REFERENCE_ITEMS = Gauge("etl_reference_items", "Éléments des référentiels GBFS chargés", ["kind"])
REFERENCE_LAST_REFRESH = Gauge(
    "etl_reference_last_refresh_timestamp_seconds",
    "Horodatage (epoch) du dernier rafraîchissement des référentiels",
)
