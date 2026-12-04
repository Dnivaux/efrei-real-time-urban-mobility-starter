"""Filtres communs aux endpoints véhicules / KPI / statistiques."""

from __future__ import annotations

from dataclasses import dataclass, field

from fastapi import HTTPException, Query
from sqlalchemy import Select, and_

from mobility_common.db.schema import vehicles_current as vc
from mobility_common.rules import BatteryLevel, VehicleStatus

_LEVELS = {lvl.value for lvl in BatteryLevel}
_STATUSES = {s.value for s in VehicleStatus}


@dataclass
class VehicleFilters:
    battery_min: float | None = None
    battery_max: float | None = None
    range_min: float | None = None
    range_max: float | None = None
    available: bool | None = None
    status: list[str] = field(default_factory=list)
    level: list[str] = field(default_factory=list)
    vehicle_type: list[str] = field(default_factory=list)
    bbox: tuple[float, float, float, float] | None = None
    search: str | None = None
    include_stale: bool = True

    def apply(self, stmt: Select) -> Select:
        conditions = []
        if self.battery_min is not None:
            conditions.append(vc.c.battery_pct >= self.battery_min)
        if self.battery_max is not None:
            conditions.append(vc.c.battery_pct < self.battery_max)
        if self.range_min is not None:
            conditions.append(vc.c.range_km >= self.range_min)
        if self.range_max is not None:
            conditions.append(vc.c.range_km <= self.range_max)
        if self.available is not None:
            conditions.append(vc.c.is_available.is_(self.available))
        if self.status:
            conditions.append(vc.c.status.in_(self.status))
        if self.level:
            conditions.append(vc.c.battery_level.in_(self.level))
        if self.vehicle_type:
            conditions.append(vc.c.vehicle_type_id.in_(self.vehicle_type))
        if self.bbox:
            min_lon, min_lat, max_lon, max_lat = self.bbox
            conditions.append(vc.c.lon.between(min_lon, max_lon))
            conditions.append(vc.c.lat.between(min_lat, max_lat))
        if self.search:
            conditions.append(vc.c.vehicle_id.startswith(self.search, autoescape=True))
        if not self.include_stale:
            conditions.append(vc.c.is_stale.is_(False))
        return stmt.where(and_(*conditions)) if conditions else stmt


def _split(values: list[str] | None) -> list[str]:
    result: list[str] = []
    for value in values or []:
        result.extend(v.strip() for v in value.split(",") if v.strip())
    return result


def parse_bbox(bbox: str | None) -> tuple[float, float, float, float] | None:
    """`minLon,minLat,maxLon,maxLat` -> tuple ; HTTP 422 si le format est invalide."""
    if not bbox:
        return None
    try:
        parts = tuple(float(p) for p in bbox.split(","))
    except ValueError as exc:
        raise HTTPException(422, "bbox invalide") from exc
    if len(parts) != 4 or parts[0] > parts[2] or parts[1] > parts[3]:
        raise HTTPException(422, "bbox doit être minLon,minLat,maxLon,maxLat")
    return parts[0], parts[1], parts[2], parts[3]


def vehicle_filters(
    battery_min: float | None = Query(None, ge=0, le=100, description="Batterie minimale (%)"),
    battery_max: float | None = Query(
        None, ge=0, le=100, description="Batterie maximale exclue (%). Ex. 20 = critiques"
    ),
    range_min: float | None = Query(None, ge=0, description="Autonomie minimale (km)"),
    range_max: float | None = Query(None, ge=0, description="Autonomie maximale (km)"),
    available: bool | None = Query(None, description="Disponibilité estimée"),
    status: list[str] | None = Query(None, description="available, reserved, disabled"),
    level: list[str] | None = Query(None, description="critical, low, ok, unknown"),
    vehicle_type: list[str] | None = Query(None, description="Identifiant(s) de type"),
    bbox: str | None = Query(
        None, description="Emprise minLon,minLat,maxLon,maxLat", pattern=r"^[-0-9.,]+$"
    ),
    q: str | None = Query(None, min_length=2, max_length=64, description="Préfixe d'identifiant"),
    include_stale: bool = Query(True, description="Inclure les remontées obsolètes"),
) -> VehicleFilters:
    if battery_min is not None and battery_max is not None and battery_min > battery_max:
        raise HTTPException(422, "battery_min doit être inférieur ou égal à battery_max")
    if range_min is not None and range_max is not None and range_min > range_max:
        raise HTTPException(422, "range_min doit être inférieur ou égal à range_max")
    statuses, levels = _split(status), _split(level)
    if set(statuses) - _STATUSES:
        raise HTTPException(422, f"status invalide ; valeurs possibles : {sorted(_STATUSES)}")
    if set(levels) - _LEVELS:
        raise HTTPException(422, f"level invalide ; valeurs possibles : {sorted(_LEVELS)}")
    parsed_bbox = parse_bbox(bbox)
    return VehicleFilters(
        battery_min=battery_min,
        battery_max=battery_max,
        range_min=range_min,
        range_max=range_max,
        available=available,
        status=statuses,
        level=levels,
        vehicle_type=_split(vehicle_type),
        bbox=parsed_bbox,
        search=q.strip() if q else None,
        include_stale=include_stale,
    )
