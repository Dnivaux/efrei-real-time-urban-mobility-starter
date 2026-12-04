"""Métriques Prometheus spécifiques : état des dépendances et des nœuds Cassandra."""

from __future__ import annotations

import time
from typing import Any

from prometheus_client import REGISTRY, Counter, Histogram
from prometheus_client.core import GaugeMetricFamily
from prometheus_client.registry import Collector
from sqlalchemy import func, select, text

from app.state import AppResources
from mobility_common.db.schema import vehicles_current

HTTP_REQUESTS = Counter(
    "http_requests_total", "Requêtes HTTP traitées", ["method", "handler", "status"]
)
HTTP_LATENCY = Histogram(
    "http_request_duration_seconds",
    "Latence des requêtes HTTP",
    ["method", "handler"],
    buckets=(0.005, 0.01, 0.025, 0.05, 0.1, 0.25, 0.5, 1, 2.5, 5),
)
EXCLUDED_PATHS = {"/metrics", "/api/health", "/api/health/ready"}


class PrometheusMiddleware:
    """Middleware ASGI : compte et chronomètre les requêtes par route (gabarit, pas URL brute)."""

    def __init__(self, app: Any) -> None:
        self.app = app

    async def __call__(self, scope: dict, receive: Any, send: Any) -> None:
        if scope["type"] != "http" or scope.get("path") in EXCLUDED_PATHS:
            await self.app(scope, receive, send)
            return
        status_holder = {"code": 500}

        async def send_wrapper(message: dict) -> None:
            if message["type"] == "http.response.start":
                status_holder["code"] = message["status"]
            await send(message)

        start = time.perf_counter()
        try:
            await self.app(scope, receive, send_wrapper)
        finally:
            route = scope.get("route")
            handler = getattr(route, "path_format", None) or getattr(route, "path", None)
            handler = handler or "unmatched"
            method = scope.get("method", "GET")
            HTTP_REQUESTS.labels(method, handler, str(status_holder["code"])).inc()
            HTTP_LATENCY.labels(method, handler).observe(time.perf_counter() - start)


class DependencyCollector(Collector):
    """Évalue l'état à chaque scrape (pas d'état périmé)."""

    def __init__(self, resources: AppResources) -> None:
        self.resources = resources

    def collect(self) -> Any:
        dep = GaugeMetricFamily(
            "mobility_dependency_up", "Dépendance joignable (1/0)", labels=["name"]
        )
        last = GaugeMetricFamily(
            "mobility_last_ingestion_timestamp_seconds", "Horodatage du snapshot servi par l'API"
        )
        pg_up = 0.0
        try:
            with self.resources.engine.connect() as conn:
                conn.execute(text("SELECT 1"))
                value = conn.execute(select(func.max(vehicles_current.c.ingested_at))).scalar()
            pg_up = 1.0
            if value is not None:
                last.add_metric([], value.timestamp())
        except Exception:  # noqa: BLE001, S110
            pass
        dep.add_metric(["postgres"], pg_up)

        hosts = self.resources.cassandra_hosts()
        dep.add_metric(["cassandra"], 1.0 if any(up for _, up in hosts) else 0.0)
        nodes = GaugeMetricFamily(
            "mobility_cassandra_node_up",
            "Nœud Cassandra vu « up » par le driver",
            labels=["address"],
        )
        for address, up in hosts:
            nodes.add_metric([address], 1.0 if up else 0.0)
        yield dep
        yield last
        yield nodes


_COLLECTOR: DependencyCollector | None = None


def bind_dependency_collector(resources: AppResources) -> DependencyCollector:
    """Enregistre le collecteur une seule fois par processus et le relie aux ressources."""
    global _COLLECTOR
    if _COLLECTOR is None:
        _COLLECTOR = DependencyCollector(resources)
        REGISTRY.register(_COLLECTOR)
    else:
        _COLLECTOR.resources = resources
    return _COLLECTOR
