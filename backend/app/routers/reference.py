"""Référentiels Dott : places de stationnement, zones réglementées et tarifs."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query

from app.deps import get_resources
from app.filters import _split, parse_bbox
from app.repositories.reference import ReferenceRepository
from app.schemas import PricingPlan, ReferenceFeatureCollection, ZoneCategorySummary
from app.state import AppResources
from mobility_common.rules import ZoneCategory

router = APIRouter(tags=["Référentiels"])
_CATEGORIES = {c.value for c in ZoneCategory}


@router.get(
    "/stations",
    response_model=ReferenceFeatureCollection,
    summary="Places de stationnement Dott (GeoJSON)",
)
def stations(
    bbox: str | None = Query(
        None, description="Emprise minLon,minLat,maxLon,maxLat", pattern=r"^[-0-9.,]+$"
    ),
    res: AppResources = Depends(get_resources),
) -> ReferenceFeatureCollection:
    data = ReferenceRepository(res.engine).stations_geojson(parse_bbox(bbox))
    return ReferenceFeatureCollection(**data)


@router.get(
    "/zones",
    response_model=ReferenceFeatureCollection,
    summary="Zones réglementées : vitesse maximale, circulation ou stationnement interdits",
)
def zones(
    category: list[str] | None = Query(
        None, description="no_ride, station_only, slow, reduced, standard"
    ),
    res: AppResources = Depends(get_resources),
) -> ReferenceFeatureCollection:
    categories = _split(category)
    if set(categories) - _CATEGORIES:
        raise HTTPException(422, f"category invalide ; valeurs possibles : {sorted(_CATEGORIES)}")
    data = ReferenceRepository(res.engine).zones_geojson([ZoneCategory(c) for c in categories])
    return ReferenceFeatureCollection(**data)


@router.get(
    "/zones/summary",
    response_model=list[ZoneCategorySummary],
    summary="Nombre de zones par catégorie",
)
def zones_summary(res: AppResources = Depends(get_resources)) -> list[ZoneCategorySummary]:
    return [ZoneCategorySummary(**z) for z in ReferenceRepository(res.engine).zone_summary()]


@router.get("/pricing", response_model=list[PricingPlan], summary="Grilles tarifaires Dott")
def pricing(res: AppResources = Depends(get_resources)) -> list[PricingPlan]:
    return [PricingPlan(**p) for p in ReferenceRepository(res.engine).pricing_plans()]
