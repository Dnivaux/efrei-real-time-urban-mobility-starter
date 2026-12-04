"""Historique : Cassandra en priorité, repli PostgreSQL pour les agrégats de flotte."""

from __future__ import annotations

import logging
from datetime import datetime, timedelta
from typing import Any

from sqlalchemy import select
from sqlalchemy.engine import Engine

from app.timeutils import as_utc
from mobility_common.db.schema import fleet_stats_snapshots as fs

logger = logging.getLogger(__name__)

FLEET_FIELDS = (
    "ingested_at",
    "total",
    "available",
    "critical",
    "low",
    "ok",
    "disabled",
    "reserved",
    "avg_battery_pct",
    "avg_range_km",
    "temperature_c",
    "precipitation_mm",
)
FLEET_CQL = (
    "SELECT ingested_at, total, available, critical, low, ok, disabled, reserved, "
    "avg_battery_pct, avg_range_km, temperature_c, precipitation_mm FROM {ks}.fleet_stats_by_day "
    "WHERE day = %s AND ingested_at >= %s AND ingested_at <= %s"
)
VEHICLE_CQL = (
    "SELECT ingested_at, battery_pct, range_km, lat, lon, status FROM {ks}.vehicle_history "
    "WHERE vehicle_id = %s AND ingested_at >= %s LIMIT %s"
)


class HistoryUnavailable(RuntimeError):
    pass


def days_between(start: datetime, end: datetime) -> list[str]:
    days, current = [], start.date()
    while current <= end.date():
        days.append(current.isoformat())
        current += timedelta(days=1)
    return days


def downsample(points: list[dict[str, Any]], max_points: int) -> list[dict[str, Any]]:
    """Réduit une série en moyennant des paquets consécutifs (conserve l'horodatage du 1er)."""
    if len(points) <= max_points:
        return points
    size = -(-len(points) // max_points)
    result = []
    for start in range(0, len(points), size):
        chunk = points[start : start + size]
        merged: dict[str, Any] = {"ingested_at": chunk[0]["ingested_at"]}
        for key in FLEET_FIELDS[1:]:
            values = [p[key] for p in chunk if p.get(key) is not None]
            if not values:
                merged[key] = None
            elif key in ("avg_battery_pct", "avg_range_km", "temperature_c", "precipitation_mm"):
                merged[key] = round(sum(values) / len(values), 2)
            else:
                merged[key] = round(sum(values) / len(values))
        result.append(merged)
    return result


class HistoryRepository:
    def __init__(
        self,
        engine: Engine,
        cassandra_session: Any | None,
        read_cl: int | None = None,
        keyspace: str = "mobility",
    ):
        self.engine = engine
        self.session = cassandra_session
        self.read_cl = read_cl
        self.fleet_cql = FLEET_CQL.format(ks=keyspace)
        self.vehicle_cql = VEHICLE_CQL.format(ks=keyspace)

    def _execute(self, query: str, params: tuple) -> Any:
        if self.read_cl is None:
            return self.session.execute(query, params)
        from cassandra.query import SimpleStatement  # pragma: no cover

        return self.session.execute(SimpleStatement(query, consistency_level=self.read_cl), params)

    def fleet(
        self, start: datetime, end: datetime, max_points: int = 300
    ) -> tuple[str, list[dict[str, Any]]]:
        if self.session is not None:
            try:
                points: list[dict[str, Any]] = []
                for day in days_between(start, end):
                    rows = self._execute(self.fleet_cql, (day, start, end))
                    points.extend({k: getattr(r, k) for k in FLEET_FIELDS} for r in rows)
                for p in points:
                    p["ingested_at"] = as_utc(p["ingested_at"])
                points.sort(key=lambda p: p["ingested_at"])
                return "cassandra", downsample(points, max_points)
            except Exception as exc:  # noqa: BLE001
                logger.warning("Lecture Cassandra impossible, repli PostgreSQL : %s", exc)
        stmt = (
            select(*[fs.c[k] for k in FLEET_FIELDS])
            .where(fs.c.ingested_at >= start, fs.c.ingested_at <= end)
            .order_by(fs.c.ingested_at)
        )
        with self.engine.connect() as conn:
            points = [dict(r._mapping) for r in conn.execute(stmt).all()]
        for p in points:
            p["ingested_at"] = as_utc(p["ingested_at"])
        return "postgres", downsample(points, max_points)

    def vehicle(self, vehicle_id: str, since: datetime, limit: int = 500) -> list[dict[str, Any]]:
        if self.session is None:
            raise HistoryUnavailable("Cassandra n'est pas configuré ou indisponible")
        try:
            rows = list(self._execute(self.vehicle_cql, (vehicle_id, since, limit)))
        except Exception as exc:  # noqa: BLE001
            raise HistoryUnavailable(f"Lecture Cassandra impossible : {exc}") from exc
        points = [
            {
                "ingested_at": as_utc(r.ingested_at),
                "battery_pct": r.battery_pct,
                "range_km": r.range_km,
                "lat": r.lat,
                "lon": r.lon,
                "status": r.status,
            }
            for r in rows
        ]
        points.sort(key=lambda p: p["ingested_at"])
        return points
