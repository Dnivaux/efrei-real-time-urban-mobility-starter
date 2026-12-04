"""Boucle d'exécution périodique avec arrêt propre (SIGTERM Kubernetes)."""

from __future__ import annotations

import logging
import signal
import threading
import time
from collections.abc import Callable
from datetime import timedelta
from typing import Any, TypeVar

from etl.config import EtlSettings, get_settings
from etl.extract import DottClient, WeatherClient
from etl.http import build_session
from etl.load_postgres import PostgresLoader
from etl.pipeline import Pipeline

logger = logging.getLogger("etl")
T = TypeVar("T")


def wait_for(
    action: Callable[[], T],
    label: str,
    attempts: int = 30,
    delay_seconds: float = 5.0,
    sleep: Callable[[float], None] = time.sleep,
) -> T:
    """Exécute `action` jusqu'à succès (dépendance pas encore prête au démarrage)."""
    for attempt in range(1, attempts + 1):
        try:
            return action()
        except Exception as exc:  # noqa: BLE001
            if attempt == attempts:
                raise
            logger.warning("%s indisponible (%d/%d) : %s", label, attempt, attempts, exc)
            sleep(delay_seconds)
    raise RuntimeError("attempts doit être >= 1")


def build_pipeline(settings: EtlSettings) -> Pipeline:  # pragma: no cover - câblage réel
    from etl.load_cassandra import CassandraLoader, ReconnectingCassandraLoader
    from mobility_common.db import cassandra as cass
    from mobility_common.db.postgres import ensure_schema, make_engine
    from mobility_common.settings import get_cassandra_settings, get_postgres_settings

    session = build_session(max_retries=settings.http_max_retries)
    engine = make_engine(get_postgres_settings())
    wait_for(lambda: ensure_schema(engine), "PostgreSQL")

    cassandra_loader = None
    cass_settings = get_cassandra_settings()
    if cass_settings.enabled:

        def connect_cassandra() -> CassandraLoader:
            cluster, cass_session = cass.connect(cass_settings)
            try:
                cass.ensure_schema(cass_session, cass_settings)
            except Exception:
                cluster.shutdown()
                raise
            return CassandraLoader(
                cass_session,
                ttl_seconds=cass_settings.history_ttl_seconds,
                keyspace=cass_settings.keyspace,
                consistency=cass.consistency_level(cass_settings.write_consistency),
            )

        cassandra_loader = ReconnectingCassandraLoader(connect_cassandra)

    dott = DottClient(session, settings.dott_discovery_url, timeout=settings.http_timeout_seconds)
    return Pipeline(
        vehicle_source=dott,
        weather_source=WeatherClient(
            session,
            settings.weather_url,
            settings.weather_latitude,
            settings.weather_longitude,
            timeout=settings.http_timeout_seconds,
        ),
        postgres=PostgresLoader(engine),
        cassandra=cassandra_loader,
        stale_after=timedelta(minutes=settings.stale_after_minutes),
        reference_source=dott,
        reference_refresh=timedelta(minutes=settings.reference_refresh_minutes),
    )


def run_forever(pipeline: Any, interval_seconds: int, stop_event: threading.Event) -> int:
    """Exécute le pipeline toutes les `interval_seconds` jusqu'à `stop_event`."""
    runs = 0
    while not stop_event.is_set():
        try:
            pipeline.run_once()
        except Exception:  # noqa: BLE001 - la boucle ne doit jamais mourir
            logger.exception("Erreur inattendue pendant l'exécution du pipeline")
        runs += 1
        stop_event.wait(interval_seconds)
    logger.info("Arrêt demandé, fin de la boucle ETL après %d exécutions", runs)
    return runs


def main(argv: list[str] | None = None) -> int:  # pragma: no cover - point d'entrée
    import argparse

    from prometheus_client import start_http_server

    parser = argparse.ArgumentParser(description="Pipeline ETL Urban Mobility")
    parser.add_argument("--once", action="store_true", help="Une seule exécution puis sortie")
    args = parser.parse_args(argv)

    settings = get_settings()
    logging.basicConfig(
        level=settings.log_level.upper(),
        format="%(asctime)s %(levelname)s [%(name)s] %(message)s",
    )
    pipeline = build_pipeline(settings)
    if args.once:
        return 0 if pipeline.run_once().status != "failed" else 1

    start_http_server(settings.metrics_port)
    logger.info(
        "ETL %s démarré — intervalle %ss, métriques sur :%s",
        settings.app_version,
        settings.interval_seconds,
        settings.metrics_port,
    )
    stop = threading.Event()
    signal.signal(signal.SIGTERM, lambda *_: stop.set())
    signal.signal(signal.SIGINT, lambda *_: stop.set())
    run_forever(pipeline, settings.interval_seconds, stop)
    return 0
