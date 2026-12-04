"""Chargement PostgreSQL : état courant (remplacement atomique), agrégats, météo, journal."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from sqlalchemy import delete, insert, select, update
from sqlalchemy.engine import Engine

from etl.transform import FleetStats
from mobility_common.db.schema import (
    fleet_stats_snapshots,
    geofencing_zones,
    ingestion_runs,
    parking_stations,
    pricing_plans,
    vehicle_types,
    vehicles_current,
    weather_observations,
)

BATCH_SIZE = 1000


class PostgresLoader:
    def __init__(self, engine: Engine) -> None:
        self.engine = engine

    def start_run(self, run_id: str, started_at: datetime) -> None:
        with self.engine.begin() as conn:
            conn.execute(
                insert(ingestion_runs).values(
                    run_id=run_id, started_at=started_at, status="running"
                )
            )

    def finish_run(self, run_id: str, **values: Any) -> None:
        with self.engine.begin() as conn:
            conn.execute(
                update(ingestion_runs).where(ingestion_runs.c.run_id == run_id).values(**values)
            )

    def load_snapshot(
        self,
        *,
        run_id: str,
        ingested_at: datetime,
        vehicles: list[dict[str, Any]],
        types: list[dict[str, Any]],
        stats: FleetStats,
        weather: dict[str, Any] | None,
    ) -> None:
        """Charge un snapshot complet dans une seule transaction (tout ou rien)."""
        with self.engine.begin() as conn:
            known_types = {t["vehicle_type_id"] for t in types}
            for vehicle in vehicles:
                known_types.add(vehicle["vehicle_type_id"])
            existing = set(conn.execute(select(vehicle_types.c.vehicle_type_id)).scalars())
            for type_id in sorted(known_types):
                payload = next(
                    (t for t in types if t["vehicle_type_id"] == type_id),
                    {"vehicle_type_id": type_id},
                )
                row = {
                    "form_factor": payload.get("form_factor"),
                    "propulsion_type": payload.get("propulsion_type"),
                    "max_range_km": payload.get("max_range_km"),
                    "updated_at": ingested_at,
                }
                if type_id in existing:
                    if payload.get("form_factor") is not None:
                        conn.execute(
                            update(vehicle_types)
                            .where(vehicle_types.c.vehicle_type_id == type_id)
                            .values(**row)
                        )
                else:
                    conn.execute(insert(vehicle_types).values(vehicle_type_id=type_id, **row))

            conn.execute(delete(vehicles_current))
            rows = [{**v, "ingested_at": ingested_at, "run_id": run_id} for v in vehicles]
            for start in range(0, len(rows), BATCH_SIZE):
                conn.execute(insert(vehicles_current), rows[start : start + BATCH_SIZE])

            if weather is not None:
                already = conn.execute(
                    select(weather_observations.c.observed_at).where(
                        weather_observations.c.observed_at == weather["observed_at"]
                    )
                ).first()
                if already is None:
                    conn.execute(
                        insert(weather_observations).values(**weather, ingested_at=ingested_at)
                    )

            conn.execute(
                insert(fleet_stats_snapshots).values(
                    run_id=run_id,
                    ingested_at=ingested_at,
                    temperature_c=(weather or {}).get("temperature_c"),
                    precipitation_mm=(weather or {}).get("precipitation_mm"),
                    **stats.__dict__,
                )
            )

    def load_reference(
        self,
        *,
        refreshed_at: datetime,
        stations: list[dict[str, Any]] | None,
        zones: list[dict[str, Any]] | None,
        pricing: list[dict[str, Any]] | None,
    ) -> None:
        """Remplace atomiquement chaque référentiel fourni ; `None` conserve l'existant.

        Une liste vide est aussi ignorée : un flux vide est bien plus souvent une panne
        de la source qu'une disparition réelle de toutes les stations.
        """
        with self.engine.begin() as conn:
            for table, rows in (
                (parking_stations, stations),
                (geofencing_zones, zones),
                (pricing_plans, pricing),
            ):
                if not rows:
                    continue
                conn.execute(delete(table))
                payload = [{**row, "refreshed_at": refreshed_at} for row in rows]
                for start in range(0, len(payload), BATCH_SIZE):
                    conn.execute(insert(table), payload[start : start + BATCH_SIZE])
