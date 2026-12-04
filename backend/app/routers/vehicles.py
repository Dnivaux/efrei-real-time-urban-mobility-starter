from __future__ import annotations

from datetime import timedelta
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Path, Query

from app.config import get_settings
from app.deps import get_resources
from app.filters import VehicleFilters, vehicle_filters
from app.repositories.history import HistoryUnavailable
from app.repositories.vehicles import VehicleRepository
from app.schemas import (
    ErrorResponse,
    GeoJSONFeatureCollection,
    Vehicle,
    VehicleHistory,
    VehiclePage,
    VehicleType,
)
from app.state import AppResources
from app.timeutils import utcnow

router = APIRouter(tags=["Véhicules"])
VEHICLE_ID = Path(..., min_length=1, max_length=64, pattern=r"^[A-Za-z0-9_.:-]+$")


@router.get("/vehicles", response_model=VehiclePage, summary="Liste paginée et filtrée")
def list_vehicles(
    filters: VehicleFilters = Depends(vehicle_filters),
    limit: int = Query(100, ge=1, le=5000),
    offset: int = Query(0, ge=0),
    sort: Literal[
        "battery_asc", "battery_desc", "range_asc", "range_desc", "recent"
    ] = "battery_asc",
    res: AppResources = Depends(get_resources),
) -> VehiclePage:
    limit = min(limit, get_settings().max_page_size)
    total, items = VehicleRepository(res.engine).list(
        filters, limit=limit, offset=offset, sort=sort
    )
    return VehiclePage(total=total, limit=limit, offset=offset, items=items)


@router.get(
    "/vehicles/geojson",
    response_model=GeoJSONFeatureCollection,
    summary="Positions au format GeoJSON pour la carte",
)
def vehicles_geojson(
    filters: VehicleFilters = Depends(vehicle_filters),
    res: AppResources = Depends(get_resources),
) -> GeoJSONFeatureCollection:
    return GeoJSONFeatureCollection(**VehicleRepository(res.engine).geojson(filters))


@router.get(
    "/vehicles/{vehicle_id}",
    response_model=Vehicle,
    responses={404: {"model": ErrorResponse}},
    summary="Fiche détaillée d'un véhicule",
)
def get_vehicle(
    vehicle_id: str = VEHICLE_ID, res: AppResources = Depends(get_resources)
) -> Vehicle:
    vehicle = VehicleRepository(res.engine).get(vehicle_id)
    if vehicle is None:
        raise HTTPException(404, f"Véhicule {vehicle_id} introuvable dans le dernier snapshot")
    return Vehicle(**vehicle)


@router.get(
    "/vehicles/{vehicle_id}/history",
    response_model=VehicleHistory,
    responses={503: {"model": ErrorResponse}},
    summary="Historique d'un véhicule (Cassandra)",
)
def vehicle_history(
    vehicle_id: str = VEHICLE_ID,
    hours: int = Query(24, ge=1, le=24 * 7),
    res: AppResources = Depends(get_resources),
) -> VehicleHistory:
    repo = res.history_repository()
    try:
        points = repo.vehicle(vehicle_id, utcnow() - timedelta(hours=hours))
    except HistoryUnavailable as exc:
        raise HTTPException(503, str(exc)) from exc
    return VehicleHistory(vehicle_id=vehicle_id, points=points)


@router.get("/vehicle-types", response_model=list[VehicleType], summary="Référentiel des types")
def list_vehicle_types(res: AppResources = Depends(get_resources)) -> list[VehicleType]:
    return [VehicleType(**t) for t in VehicleRepository(res.engine).vehicle_types()]
