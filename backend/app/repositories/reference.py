"""Référentiels GBFS : places de stationnement, zones réglementées, tarifs (PostgreSQL)."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.engine import Engine

from app.timeutils import as_utc
from mobility_common.db.schema import geofencing_zones as gz
from mobility_common.db.schema import parking_stations as ps
from mobility_common.db.schema import pricing_plans as pp
from mobility_common.rules import ZONE_CATEGORY_LABELS, ZoneCategory


def _collection(features: list[dict[str, Any]], refreshed_at: datetime | None) -> dict[str, Any]:
    return {
        "type": "FeatureCollection",
        "features": features,
        "count": len(features),
        "refreshed_at": as_utc(refreshed_at),
    }


class ReferenceRepository:
    def __init__(self, engine: Engine) -> None:
        self.engine = engine

    def stations_geojson(
        self, bbox: tuple[float, float, float, float] | None = None
    ) -> dict[str, Any]:
        stmt = select(ps.c.station_id, ps.c.name, ps.c.lat, ps.c.lon, ps.c.capacity)
        if bbox is not None:
            min_lon, min_lat, max_lon, max_lat = bbox
            stmt = stmt.where(
                ps.c.lon.between(min_lon, max_lon), ps.c.lat.between(min_lat, max_lat)
            )
        with self.engine.connect() as conn:
            rows = conn.execute(stmt.order_by(ps.c.station_id)).all()
            refreshed = conn.execute(select(func.max(ps.c.refreshed_at))).scalar()
        features = [
            {
                "type": "Feature",
                "id": index,
                "geometry": {"type": "Point", "coordinates": [r.lon, r.lat]},
                "properties": {"id": r.station_id, "name": r.name, "capacity": r.capacity},
            }
            for index, r in enumerate(rows)
        ]
        return _collection(features, refreshed)

    def zones_geojson(self, categories: list[ZoneCategory] | None = None) -> dict[str, Any]:
        stmt = select(gz).order_by(gz.c.category, gz.c.zone_id)
        if categories:
            stmt = stmt.where(gz.c.category.in_([c.value for c in categories]))
        with self.engine.connect() as conn:
            rows = conn.execute(stmt).all()
            refreshed = conn.execute(select(func.max(gz.c.refreshed_at))).scalar()
        features = [
            {
                "type": "Feature",
                "id": index,
                "geometry": r.geometry,
                "properties": {
                    "id": r.zone_id,
                    "name": r.name,
                    "category": r.category,
                    "label": ZONE_CATEGORY_LABELS.get(ZoneCategory(r.category), r.category),
                    "max_speed_kph": r.max_speed_kph,
                    "ride_allowed": r.ride_allowed,
                    "ride_through_allowed": r.ride_through_allowed,
                    "station_parking": r.station_parking,
                },
            }
            for index, r in enumerate(rows)
        ]
        return _collection(features, refreshed)

    def zone_summary(self) -> list[dict[str, Any]]:
        with self.engine.connect() as conn:
            counts = dict(
                conn.execute(select(gz.c.category, func.count()).group_by(gz.c.category)).all()
            )
        return [
            {"category": c.value, "label": ZONE_CATEGORY_LABELS[c], "count": counts.get(c.value, 0)}
            for c in ZoneCategory
        ]

    def pricing_plans(self) -> list[dict[str, Any]]:
        with self.engine.connect() as conn:
            rows = conn.execute(select(pp).order_by(pp.c.unlock_price, pp.c.plan_id)).all()
        plans = []
        for row in rows:
            data = dict(row._mapping)
            data["refreshed_at"] = as_utc(data["refreshed_at"])
            plans.append(data)
        return plans
