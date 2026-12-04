from __future__ import annotations

from datetime import datetime, timedelta

from fastapi import APIRouter, Depends, HTTPException, Query

from app.deps import get_resources
from app.filters import VehicleFilters, vehicle_filters
from app.repositories.vehicles import VehicleRepository
from app.schemas import CountItem, Distribution, FleetHistory, Kpis
from app.state import AppResources
from app.timeutils import as_utc, utcnow

router = APIRouter(tags=["Indicateurs"])


@router.get("/kpis", response_model=Kpis, summary="Les indicateurs clés du tableau de bord")
def kpis(
    filters: VehicleFilters = Depends(vehicle_filters), res: AppResources = Depends(get_resources)
) -> Kpis:
    return Kpis(**VehicleRepository(res.engine).kpis(filters))


@router.get("/stats/battery-distribution", response_model=Distribution)
def battery_distribution(
    filters: VehicleFilters = Depends(vehicle_filters), res: AppResources = Depends(get_resources)
) -> Distribution:
    return Distribution(**VehicleRepository(res.engine).battery_distribution(filters))


@router.get("/stats/range-distribution", response_model=Distribution)
def range_distribution(
    filters: VehicleFilters = Depends(vehicle_filters), res: AppResources = Depends(get_resources)
) -> Distribution:
    return Distribution(**VehicleRepository(res.engine).range_distribution(filters))


@router.get("/stats/status", response_model=list[CountItem], summary="Répartition des statuts")
def status_breakdown(
    filters: VehicleFilters = Depends(vehicle_filters), res: AppResources = Depends(get_resources)
) -> list[CountItem]:
    return [CountItem(**c) for c in VehicleRepository(res.engine).status_breakdown(filters)]


@router.get(
    "/stats/battery-levels", response_model=list[CountItem], summary="Critique / faible / correct"
)
def level_breakdown(
    filters: VehicleFilters = Depends(vehicle_filters), res: AppResources = Depends(get_resources)
) -> list[CountItem]:
    return [CountItem(**c) for c in VehicleRepository(res.engine).level_breakdown(filters)]


@router.get(
    "/history/fleet",
    response_model=FleetHistory,
    summary="Évolution de la flotte (batterie moyenne, critiques, météo)",
)
def fleet_history(
    hours: int = Query(24, ge=1, le=24 * 30, description="Fenêtre glissante si start/end absents"),
    start: datetime | None = Query(None, description="Début ISO 8601"),
    end: datetime | None = Query(None, description="Fin ISO 8601"),
    max_points: int = Query(300, ge=10, le=2000),
    res: AppResources = Depends(get_resources),
) -> FleetHistory:
    end_at = as_utc(end) or utcnow()
    start_at = as_utc(start) or end_at - timedelta(hours=hours)
    if start_at >= end_at:
        raise HTTPException(422, "start doit précéder end")
    if end_at - start_at > timedelta(days=31):
        raise HTTPException(422, "La période demandée ne peut excéder 31 jours")
    repo = res.history_repository()
    source, points = repo.fleet(start_at, end_at, max_points=max_points)
    return FleetHistory(source=source, start=start_at, end=end_at, points=points)
