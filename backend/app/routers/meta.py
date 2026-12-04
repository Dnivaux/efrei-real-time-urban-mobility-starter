from __future__ import annotations

from datetime import timedelta

from fastapi import APIRouter, Depends, HTTPException, Query

from app.config import get_settings
from app.deps import get_resources
from app.repositories.ingestion import IngestionRepository
from app.repositories.weather import WeatherRepository
from app.schemas import ErrorResponse, IngestionRun, Meta, WeatherObservation
from app.state import AppResources
from app.timeutils import utcnow
from mobility_common.rules import (
    AVAILABILITY_RULE,
    BATTERY_LEVEL_LABELS,
    CRITICAL_BATTERY_THRESHOLD,
    LOW_BATTERY_THRESHOLD,
)

router = APIRouter()


@router.get("/meta", response_model=Meta, tags=["Méta"], summary="Règles métier et sources")
def meta() -> Meta:
    settings = get_settings()
    return Meta(
        version=settings.app_version,
        environment=settings.app_env,
        refresh_interval_seconds=settings.etl_interval_seconds,
        thresholds={"critical": CRITICAL_BATTERY_THRESHOLD, "low": LOW_BATTERY_THRESHOLD},
        battery_levels={k.value: v for k, v in BATTERY_LEVEL_LABELS.items()},
        availability_rule=AVAILABILITY_RULE,
        sources=[
            {
                "name": "Dott GBFS Paris",
                "url": "https://gbfs.api.ridedott.com/public/v2/paris/gbfs.json",
            },
            {"name": "Open-Meteo", "url": "https://open-meteo.com/", "license": "CC BY 4.0"},
        ],
    )


@router.get("/ingestion/runs", response_model=list[IngestionRun], tags=["Méta"])
def ingestion_runs(
    limit: int = Query(20, ge=1, le=200), res: AppResources = Depends(get_resources)
) -> list[IngestionRun]:
    return [IngestionRun(**r) for r in IngestionRepository(res.engine).runs(limit)]


@router.get(
    "/ingestion/latest",
    response_model=IngestionRun,
    responses={404: {"model": ErrorResponse}},
    tags=["Méta"],
)
def latest_ingestion(res: AppResources = Depends(get_resources)) -> IngestionRun:
    run = IngestionRepository(res.engine).latest_success()
    if run is None:
        raise HTTPException(404, "Aucune ingestion réussie pour le moment")
    return IngestionRun(**run)


@router.get(
    "/weather/current",
    response_model=WeatherObservation,
    responses={404: {"model": ErrorResponse}},
    tags=["Météo"],
)
def current_weather(res: AppResources = Depends(get_resources)) -> WeatherObservation:
    observation = WeatherRepository(res.engine).latest()
    if observation is None:
        raise HTTPException(404, "Aucune observation météo disponible")
    return WeatherObservation(**observation)


@router.get("/weather/history", response_model=list[WeatherObservation], tags=["Météo"])
def weather_history(
    hours: int = Query(24, ge=1, le=24 * 30), res: AppResources = Depends(get_resources)
) -> list[WeatherObservation]:
    rows = WeatherRepository(res.engine).history(utcnow() - timedelta(hours=hours))
    return [WeatherObservation(**r) for r in rows]
