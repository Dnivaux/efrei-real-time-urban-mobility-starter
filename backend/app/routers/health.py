from __future__ import annotations

import time

from fastapi import APIRouter, Depends, Response, status
from sqlalchemy import text

from app.config import get_settings
from app.deps import get_resources
from app.schemas import HealthResponse
from app.state import AppResources

router = APIRouter(tags=["Santé"])
STARTED_AT = time.monotonic()


@router.get("/health", response_model=HealthResponse, summary="Liveness : le processus répond")
def health() -> HealthResponse:
    return HealthResponse(
        status="ok",
        version=get_settings().app_version,
        uptime_seconds=round(time.monotonic() - STARTED_AT, 1),
    )


@router.get(
    "/health/ready",
    response_model=HealthResponse,
    summary="Readiness : PostgreSQL requis, Cassandra optionnel (mode dégradé)",
    responses={503: {"model": HealthResponse}},
)
def readiness(response: Response, res: AppResources = Depends(get_resources)) -> HealthResponse:
    checks: dict[str, str] = {}
    try:
        with res.engine.connect() as conn:
            conn.execute(text("SELECT 1"))
        checks["postgres"] = "up"
    except Exception:  # noqa: BLE001
        checks["postgres"] = "down"

    res.ensure_cassandra()
    hosts = res.cassandra_hosts()
    if not res.cassandra_expected:
        checks["cassandra"] = "disabled"
    elif res.cassandra_session is None:
        checks["cassandra"] = "down"
    elif hosts and any(up for _, up in hosts):
        checks["cassandra"] = f"up ({sum(up for _, up in hosts)}/{len(hosts)} nœuds)"
    else:
        checks["cassandra"] = "down"

    if checks["postgres"] == "down":
        overall = "down"
        response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE
    elif checks["cassandra"].startswith("up") or checks["cassandra"] == "disabled":
        overall = "ok"
    else:
        overall = "degraded"
    return HealthResponse(
        status=overall,
        version=get_settings().app_version,
        uptime_seconds=round(time.monotonic() - STARTED_AT, 1),
        checks=checks,
    )
