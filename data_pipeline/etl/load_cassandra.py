"""Chargement Cassandra : historisation des snapshots (écritures concurrentes préparées)."""

from __future__ import annotations

import logging
from datetime import datetime
from typing import Any

from etl.transform import FleetStats

logger = logging.getLogger(__name__)

VEHICLE_HISTORY_INSERT = (
    "INSERT INTO {ks}.vehicle_history (vehicle_id, ingested_at, lat, lon, battery_pct, range_km, "
    "is_disabled, is_reserved, is_available, battery_level, status, run_id) "
    "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?) USING TTL ?"
)
FLEET_STATS_INSERT = (
    "INSERT INTO {ks}.fleet_stats_by_day (day, ingested_at, run_id, total, available, disabled, "
    "reserved, critical, low, ok, avg_battery_pct, avg_range_km, temperature_c, "
    "precipitation_mm) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)"
)


class CassandraLoader:
    def __init__(
        self,
        session: Any,
        *,
        ttl_seconds: int,
        keyspace: str = "mobility",
        consistency: int | None = None,
        concurrency: int = 64,
        execute_concurrent: Any = None,
    ) -> None:
        self.session = session
        self.ttl_seconds = ttl_seconds
        self.concurrency = concurrency
        self._vehicle_stmt = session.prepare(VEHICLE_HISTORY_INSERT.format(ks=keyspace))
        self._fleet_stmt = session.prepare(FLEET_STATS_INSERT.format(ks=keyspace))
        if consistency is not None:
            self._vehicle_stmt.consistency_level = consistency
            self._fleet_stmt.consistency_level = consistency
        if execute_concurrent is None:  # pragma: no cover - dépend du driver réel
            from cassandra.concurrent import execute_concurrent_with_args

            execute_concurrent = execute_concurrent_with_args
        self._execute_concurrent = execute_concurrent

    def load_snapshot(
        self,
        *,
        run_id: str,
        ingested_at: datetime,
        vehicles: list[dict[str, Any]],
        stats: FleetStats,
        weather: dict[str, Any] | None,
    ) -> int:
        params = [
            (
                v["vehicle_id"],
                ingested_at,
                v["lat"],
                v["lon"],
                v["battery_pct"],
                v["range_km"],
                v["is_disabled"],
                v["is_reserved"],
                v["is_available"],
                v["battery_level"],
                v["status"],
                run_id,
                self.ttl_seconds,
            )
            for v in vehicles
        ]
        failed = self._write(params, self.concurrency)
        if failed:
            # Les INSERT sont idempotents (même clé, mêmes valeurs) : une relance est sans risque.
            # Seconde passe avec une concurrence réduite pour absorber les timeouts ponctuels.
            logger.warning(
                "%d écritures Cassandra en échec sur %d (%s) : nouvelle tentative",
                len(failed),
                len(params),
                type(failed[0][1]).__name__,
            )
            failed = self._write([p for p, _ in failed], max(1, self.concurrency // 8))
        if failed:
            logger.warning("%d écritures Cassandra définitivement en échec", len(failed))
            if len(failed) == len(params):
                raise RuntimeError(f"Toutes les écritures Cassandra ont échoué : {failed[0][1]}")

        self.session.execute(
            self._fleet_stmt,
            (
                ingested_at.strftime("%Y-%m-%d"),
                ingested_at,
                run_id,
                stats.total,
                stats.available,
                stats.disabled,
                stats.reserved,
                stats.critical,
                stats.low,
                stats.ok,
                stats.avg_battery_pct,
                stats.avg_range_km,
                (weather or {}).get("temperature_c"),
                (weather or {}).get("precipitation_mm"),
            ),
        )
        return len(params) - len(failed)

    def _write(self, params: list[tuple[Any, ...]], concurrency: int) -> list[tuple[Any, Any]]:
        """Écrit en parallèle ; retourne [(paramètres, erreur)] des écritures en échec."""
        results = self._execute_concurrent(
            self.session,
            self._vehicle_stmt,
            params,
            concurrency=concurrency,
            raise_on_first_error=False,
        )
        return [(p, r[1]) for p, r in zip(params, results, strict=True) if not r[0]]


class ReconnectingCassandraLoader:
    """Enveloppe qui (re)connecte Cassandra à la demande.

    Sous Kubernetes, l'ETL démarre souvent avant que les 3 nœuds Cassandra soient prêts :
    au lieu de désactiver l'historique jusqu'au prochain redémarrage, chaque cycle retente
    la connexion. Tant qu'elle échoue, le run est marqué « partial » (PostgreSQL reste servi).
    """

    def __init__(self, connect: Any) -> None:
        self._connect = connect
        self._loader: Any | None = None

    @property
    def connected(self) -> bool:
        return self._loader is not None

    def load_snapshot(self, **kwargs: Any) -> int:
        if self._loader is None:
            self._loader = self._connect()
            logger.info("Connexion à Cassandra établie")
        return self._loader.load_snapshot(**kwargs)
