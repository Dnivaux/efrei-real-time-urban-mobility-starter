"""Point d'entrée FastAPI : `uvicorn app.main:app`."""

from __future__ import annotations

import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.responses import JSONResponse, Response
from prometheus_client import CONTENT_TYPE_LATEST, REGISTRY, generate_latest

from app.config import get_settings
from app.metrics import PrometheusMiddleware, bind_dependency_collector
from app.routers import health, meta, reference, stats, vehicles
from app.state import AppResources

logger = logging.getLogger("api")

DESCRIPTION = """
API de la plateforme **Real-Time Urban Mobility Intelligence** (Dott Paris + Open-Meteo).

* Données courantes et agrégats : **PostgreSQL**
* Historique des snapshots : **Cassandra** (RF=3 en production)
* Toutes les routes véhicules / KPI / statistiques acceptent les mêmes filtres.
"""


def build_resources() -> AppResources:  # pragma: no cover - câblage réel
    from mobility_common.db import cassandra as cass
    from mobility_common.db.postgres import ensure_schema, make_engine
    from mobility_common.settings import get_cassandra_settings, get_postgres_settings

    engine = make_engine(get_postgres_settings())
    try:
        ensure_schema(engine)
    except Exception as exc:  # noqa: BLE001
        logger.error("PostgreSQL indisponible au démarrage : %s", exc)
    resources = AppResources(engine=engine)
    cass_settings = get_cassandra_settings()
    if cass_settings.enabled:

        def connect_cassandra() -> tuple[object, object]:
            cluster, session = cass.connect(cass_settings)
            try:
                cass.ensure_schema(session, cass_settings)
            except Exception:
                cluster.shutdown()
                raise
            return cluster, session

        resources.cassandra_connector = connect_cassandra
        resources.cassandra_read_cl = cass.consistency_level(cass_settings.read_consistency)
        resources.cassandra_keyspace = cass_settings.keyspace
        if not resources.ensure_cassandra():
            logger.error(
                "Cassandra indisponible : historique servi par PostgreSQL, reconnexion auto"
            )
    return resources


def create_app(resources: AppResources | None = None) -> FastAPI:
    settings = get_settings()
    logging.basicConfig(
        level=settings.log_level.upper(),
        format="%(asctime)s %(levelname)s [%(name)s] %(message)s",
    )

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        if getattr(app.state, "resources", None) is None:  # pragma: no cover
            app.state.resources = build_resources()
        bind_dependency_collector(app.state.resources)
        yield
        res: AppResources = app.state.resources
        if res.cassandra_cluster is not None:
            res.cassandra_cluster.shutdown()
        res.engine.dispose()

    app = FastAPI(
        title="Urban Mobility Intelligence API",
        version=settings.app_version,
        description=DESCRIPTION,
        docs_url="/api/docs",
        redoc_url="/api/redoc",
        openapi_url="/api/openapi.json",
        lifespan=lifespan,
    )
    app.state.resources = resources
    app.add_middleware(GZipMiddleware, minimum_size=1024)
    app.add_middleware(PrometheusMiddleware)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origin_list,
        allow_methods=["GET"],
        allow_headers=["*"],
    )

    @app.exception_handler(Exception)
    async def unhandled(_: Request, exc: Exception) -> JSONResponse:
        logger.exception("Erreur non gérée : %s", exc)
        return JSONResponse(status_code=500, content={"detail": "Erreur interne du serveur"})

    for router in (health.router, vehicles.router, stats.router, meta.router, reference.router):
        app.include_router(router, prefix="/api")

    @app.get("/metrics", include_in_schema=False)
    def metrics() -> Response:
        return Response(generate_latest(REGISTRY), media_type=CONTENT_TYPE_LATEST)

    return app


app = create_app()
