"""Accès aux données courantes (PostgreSQL)."""

from __future__ import annotations

from typing import Any

from sqlalchemy import case, func, select
from sqlalchemy.engine import Engine

from app.filters import VehicleFilters
from app.timeutils import as_utc, utcnow
from mobility_common.db.schema import vehicle_types as vt
from mobility_common.db.schema import vehicles_current as vc
from mobility_common.rules import BATTERY_LEVEL_LABELS, BatteryLevel, battery_level

BATTERY_BUCKET_WIDTH = 10
RANGE_BUCKET_WIDTH_KM = 10

STATUS_LABELS = {
    "available": "Disponibles",
    "reserved": "Réservés",
    "disabled": "Désactivés",
}


def _row_to_vehicle(row: Any) -> dict[str, Any]:
    data = dict(row._mapping)
    data["last_reported"] = as_utc(data.get("last_reported"))
    data["ingested_at"] = as_utc(data.get("ingested_at"))
    return data


VEHICLE_COLUMNS = [
    vc.c.vehicle_id,
    vc.c.vehicle_type_id,
    vc.c.lat,
    vc.c.lon,
    vc.c.battery_pct,
    vc.c.range_km,
    vc.c.is_disabled,
    vc.c.is_reserved,
    vc.c.is_available,
    vc.c.battery_level,
    vc.c.status,
    vc.c.is_stale,
    vc.c.last_reported,
    vc.c.ingested_at,
]


class VehicleRepository:
    def __init__(self, engine: Engine) -> None:
        self.engine = engine

    def list(
        self, filters: VehicleFilters, *, limit: int, offset: int, sort: str = "battery_asc"
    ) -> tuple[int, list[dict[str, Any]]]:
        order = {
            "battery_asc": vc.c.battery_pct.asc(),
            "battery_desc": vc.c.battery_pct.desc(),
            "range_asc": vc.c.range_km.asc(),
            "range_desc": vc.c.range_km.desc(),
            "recent": vc.c.last_reported.desc(),
        }[sort]
        with self.engine.connect() as conn:
            total = conn.execute(filters.apply(select(func.count()).select_from(vc))).scalar_one()
            rows = conn.execute(
                filters.apply(select(*VEHICLE_COLUMNS))
                .order_by(order, vc.c.vehicle_id)
                .limit(limit)
                .offset(offset)
            ).all()
        return int(total), [_row_to_vehicle(r) for r in rows]

    def get(self, vehicle_id: str) -> dict[str, Any] | None:
        with self.engine.connect() as conn:
            row = conn.execute(
                select(*VEHICLE_COLUMNS).where(vc.c.vehicle_id == vehicle_id)
            ).first()
        return _row_to_vehicle(row) if row else None

    def geojson(self, filters: VehicleFilters) -> dict[str, Any]:
        stmt = filters.apply(
            select(
                vc.c.vehicle_id,
                vc.c.lat,
                vc.c.lon,
                vc.c.battery_pct,
                vc.c.range_km,
                vc.c.battery_level,
                vc.c.status,
                vc.c.vehicle_type_id,
                vc.c.is_stale,
            )
        )
        with self.engine.connect() as conn:
            rows = conn.execute(stmt).all()
            ingested = conn.execute(select(func.max(vc.c.ingested_at))).scalar()
        features = [
            {
                "type": "Feature",
                "id": index,
                "geometry": {"type": "Point", "coordinates": [round(r.lon, 6), round(r.lat, 6)]},
                "properties": {
                    "id": r.vehicle_id,
                    "battery": r.battery_pct,
                    "range": r.range_km,
                    "level": r.battery_level,
                    "status": r.status,
                    "type": r.vehicle_type_id,
                    "stale": bool(r.is_stale),
                },
            }
            for index, r in enumerate(rows)
        ]
        return {"features": features, "count": len(features), "ingested_at": as_utc(ingested)}

    def kpis(self, filters: VehicleFilters) -> dict[str, Any]:
        def count_if(condition: Any) -> Any:
            return func.coalesce(func.sum(case((condition, 1), else_=0)), 0)

        stmt = filters.apply(
            select(
                func.count().label("total"),
                count_if(vc.c.is_available.is_(True)).label("available"),
                func.avg(vc.c.battery_pct).label("avg_battery"),
                count_if(vc.c.battery_level == BatteryLevel.CRITICAL.value).label("critical"),
                count_if(vc.c.battery_level == BatteryLevel.LOW.value).label("low"),
                count_if(vc.c.is_disabled.is_(True)).label("disabled"),
                count_if(vc.c.is_reserved.is_(True)).label("reserved"),
                func.avg(vc.c.range_km).label("avg_range"),
            ).select_from(vc)
        )
        with self.engine.connect() as conn:
            row = conn.execute(stmt).one()
            last = as_utc(conn.execute(select(func.max(vc.c.ingested_at))).scalar())
        total = int(row.total or 0)
        return {
            "total_vehicles": total,
            "available_vehicles": int(row.available),
            "average_battery_pct": None
            if row.avg_battery is None
            else round(float(row.avg_battery), 1),
            "critical_vehicles": int(row.critical),
            "low_vehicles": int(row.low),
            "disabled_vehicles": int(row.disabled),
            "reserved_vehicles": int(row.reserved),
            "average_range_km": None if row.avg_range is None else round(float(row.avg_range), 1),
            "availability_rate_pct": round(100 * int(row.available) / total, 1) if total else None,
            "last_ingestion_at": last,
            "data_age_seconds": round((utcnow() - last).total_seconds(), 1) if last else None,
        }

    def _values(self, filters: VehicleFilters, column: Any) -> list[float]:
        with self.engine.connect() as conn:
            return [
                float(v)
                for v in conn.execute(
                    filters.apply(select(column).where(column.is_not(None)))
                ).scalars()
            ]

    def battery_distribution(self, filters: VehicleFilters) -> dict[str, Any]:
        values = self._values(filters, vc.c.battery_pct)
        counts = [0] * (100 // BATTERY_BUCKET_WIDTH)
        for value in values:
            counts[min(int(value // BATTERY_BUCKET_WIDTH), len(counts) - 1)] += 1
        buckets = [
            {
                "label": f"{i * BATTERY_BUCKET_WIDTH}–{(i + 1) * BATTERY_BUCKET_WIDTH} %",
                "min": i * BATTERY_BUCKET_WIDTH,
                "max": (i + 1) * BATTERY_BUCKET_WIDTH,
                "count": c,
                "level": battery_level(i * BATTERY_BUCKET_WIDTH).value,
            }
            for i, c in enumerate(counts)
        ]
        return {"unit": "%", "buckets": buckets, "total": len(values)}

    def range_distribution(self, filters: VehicleFilters) -> dict[str, Any]:
        values = self._values(filters, vc.c.range_km)
        top = max([RANGE_BUCKET_WIDTH_KM * 8, *values]) if values else RANGE_BUCKET_WIDTH_KM * 8
        size = int(top // RANGE_BUCKET_WIDTH_KM) + 1
        counts = [0] * size
        for value in values:
            counts[int(value // RANGE_BUCKET_WIDTH_KM)] += 1
        while len(counts) > 1 and counts[-1] == 0:
            counts.pop()
        buckets = [
            {
                "label": f"{i * RANGE_BUCKET_WIDTH_KM}–{(i + 1) * RANGE_BUCKET_WIDTH_KM} km",
                "min": i * RANGE_BUCKET_WIDTH_KM,
                "max": (i + 1) * RANGE_BUCKET_WIDTH_KM,
                "count": c,
            }
            for i, c in enumerate(counts)
        ]
        return {"unit": "km", "buckets": buckets, "total": len(values)}

    def status_breakdown(self, filters: VehicleFilters) -> list[dict[str, Any]]:
        with self.engine.connect() as conn:
            rows = conn.execute(
                filters.apply(select(vc.c.status, func.count().label("n")).group_by(vc.c.status))
            ).all()
        counts = {r.status: int(r.n) for r in rows}
        return [
            {"key": k, "label": label, "count": counts.get(k, 0)}
            for k, label in STATUS_LABELS.items()
        ]

    def level_breakdown(self, filters: VehicleFilters) -> list[dict[str, Any]]:
        with self.engine.connect() as conn:
            rows = conn.execute(
                filters.apply(
                    select(vc.c.battery_level, func.count().label("n")).group_by(vc.c.battery_level)
                )
            ).all()
        counts = {r.battery_level: int(r.n) for r in rows}
        return [
            {
                "key": lvl.value,
                "label": BATTERY_LEVEL_LABELS[lvl],
                "count": counts.get(lvl.value, 0),
            }
            for lvl in BatteryLevel
            if lvl is not BatteryLevel.UNKNOWN or counts.get(lvl.value)
        ]

    def vehicle_types(self) -> list[dict[str, Any]]:
        stmt = (
            select(
                vt.c.vehicle_type_id,
                vt.c.form_factor,
                vt.c.propulsion_type,
                vt.c.max_range_km,
                func.count(vc.c.vehicle_id).label("count"),
            )
            .select_from(vt.outerjoin(vc, vc.c.vehicle_type_id == vt.c.vehicle_type_id))
            .group_by(
                vt.c.vehicle_type_id, vt.c.form_factor, vt.c.propulsion_type, vt.c.max_range_km
            )
            .order_by(vt.c.vehicle_type_id)
        )
        with self.engine.connect() as conn:
            return [dict(r._mapping) for r in conn.execute(stmt).all()]
