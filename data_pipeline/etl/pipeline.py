"""Orchestration d'une exécution : Extract -> Transform -> Load (PostgreSQL puis Cassandra)."""

from __future__ import annotations

import logging
import time
import uuid
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from typing import Any, Protocol

from etl import metrics
from etl.http import SourceError
from etl.transform import (
    compute_fleet_stats,
    dataframe_to_records,
    transform_pricing_plans,
    transform_stations,
    transform_vehicle_types,
    transform_vehicles,
    transform_weather,
    transform_zones,
)

logger = logging.getLogger(__name__)


class VehicleSource(Protocol):
    def fetch(self) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]: ...


class WeatherSource(Protocol):
    def fetch(self) -> dict[str, Any]: ...


class ReferenceSource(Protocol):
    def fetch_reference(self) -> Any: ...  # etl.extract.ReferenceData


@dataclass
class RunResult:
    run_id: str
    status: str  # success | partial | failed
    vehicles_valid: int = 0
    cassandra_written: bool = False
    errors: list[str] = field(default_factory=list)


@dataclass
class Pipeline:
    vehicle_source: VehicleSource
    weather_source: WeatherSource
    postgres: Any
    cassandra: Any | None = None
    stale_after: timedelta = timedelta(hours=1)
    #: Stations, zones et tarifs évoluent peu : rafraîchis au 1er run puis à cette fréquence.
    reference_source: ReferenceSource | None = None
    reference_refresh: timedelta = timedelta(hours=1)
    _reference_refreshed_at: datetime | None = field(default=None, init=False, repr=False)

    def run_once(self, now: datetime | None = None) -> RunResult:
        started = time.monotonic()
        ingested_at = (now or datetime.now(UTC)).replace(microsecond=0)
        run_id = str(uuid.uuid4())
        result = RunResult(run_id=run_id, status="failed")
        self.postgres.start_run(run_id, ingested_at)

        try:
            raw_vehicles, raw_types = self.vehicle_source.fetch()
            metrics.SOURCE_UP.labels("dott").set(1)
        except SourceError as exc:
            metrics.SOURCE_UP.labels("dott").set(0)
            return self._fail(result, f"Dott indisponible : {exc}", started)

        weather = None
        try:
            weather = transform_weather(self.weather_source.fetch())
            metrics.SOURCE_UP.labels("open_meteo").set(1)
        except SourceError as exc:  # la météo est un enrichissement non bloquant
            metrics.SOURCE_UP.labels("open_meteo").set(0)
            result.errors.append(f"Open-Meteo indisponible : {exc}")
            logger.warning("Météo indisponible, snapshot sans enrichissement : %s", exc)

        df, quality = transform_vehicles(
            raw_vehicles, now=ingested_at, stale_after=self.stale_after
        )
        vehicles = dataframe_to_records(df)
        types = transform_vehicle_types(raw_types)
        stats = compute_fleet_stats(df)

        try:
            self.postgres.load_snapshot(
                run_id=run_id,
                ingested_at=ingested_at,
                vehicles=vehicles,
                types=types,
                stats=stats,
                weather=weather,
            )
        except Exception as exc:  # noqa: BLE001 - toute erreur SQL fait échouer le run
            metrics.STORAGE_WRITE_ERRORS.labels("postgres").inc()
            return self._fail(result, f"Écriture PostgreSQL impossible : {exc}", started, quality)

        if self.cassandra is not None:
            try:
                self.cassandra.load_snapshot(
                    run_id=run_id,
                    ingested_at=ingested_at,
                    vehicles=vehicles,
                    stats=stats,
                    weather=weather,
                )
                result.cassandra_written = True
            except Exception as exc:  # noqa: BLE001 - historique non bloquant
                metrics.STORAGE_WRITE_ERRORS.labels("cassandra").inc()
                result.errors.append(f"Écriture Cassandra impossible : {exc}")
                logger.error("Historisation Cassandra en échec : %s", exc)

        self._refresh_reference(ingested_at, result)

        result.vehicles_valid = quality.valid_count
        result.status = "success" if not result.errors else "partial"
        self.postgres.finish_run(
            run_id,
            finished_at=datetime.now(UTC),
            status=result.status,
            vehicles_raw=quality.raw_count,
            vehicles_valid=quality.valid_count,
            vehicles_rejected=quality.rejected_count,
            quality=quality.to_dict(),
            cassandra_written=result.cassandra_written,
            error_message="; ".join(result.errors) or None,
        )

        metrics.RUNS.labels(result.status).inc()
        metrics.RUN_DURATION.observe(time.monotonic() - started)
        metrics.LAST_SUCCESS.set(ingested_at.timestamp())
        metrics.VEHICLES_INGESTED.set(quality.valid_count)
        for reason, count in quality.rejected_by_reason.items():
            metrics.VEHICLES_REJECTED.labels(reason).set(count)
        for state in ("available", "disabled", "reserved", "critical", "low", "ok"):
            metrics.FLEET.labels(state).set(getattr(stats, state))
        if stats.avg_battery_pct is not None:
            metrics.AVG_BATTERY.set(stats.avg_battery_pct)

        logger.info(
            "Snapshot %s : %s — %d véhicules valides / %d bruts (%d critiques)",
            run_id,
            result.status,
            quality.valid_count,
            quality.raw_count,
            stats.critical,
        )
        return result

    def _refresh_reference(self, now: datetime, result: RunResult) -> None:
        """Rafraîchit stations / zones / tarifs si l'échéance est passée (non bloquant)."""
        if self.reference_source is None:
            return
        last = self._reference_refreshed_at
        if last is not None and now - last < self.reference_refresh:
            return
        try:
            reference = self.reference_source.fetch_reference()
            stations = (
                transform_stations(reference.stations) if reference.stations is not None else None
            )
            zones = transform_zones(reference.zones) if reference.zones is not None else None
            pricing = (
                transform_pricing_plans(reference.pricing_plans, reference.vehicle_types)
                if reference.pricing_plans is not None
                else None
            )
            self.postgres.load_reference(
                refreshed_at=now, stations=stations, zones=zones, pricing=pricing
            )
        except Exception as exc:  # noqa: BLE001 - référentiels non bloquants
            metrics.STORAGE_WRITE_ERRORS.labels("postgres").inc()
            result.errors.append(f"Référentiels non rafraîchis : {exc}")
            logger.error("Rafraîchissement des référentiels en échec : %s", exc)
            return
        result.errors.extend(reference.errors)
        self._reference_refreshed_at = now
        metrics.REFERENCE_LAST_REFRESH.set(now.timestamp())
        for kind, rows in (("stations", stations), ("zones", zones), ("pricing_plans", pricing)):
            if rows is not None:
                metrics.REFERENCE_ITEMS.labels(kind).set(len(rows))
        logger.info(
            "Référentiels rafraîchis : %s stations, %s zones, %s tarifs",
            *(len(r) if r is not None else "—" for r in (stations, zones, pricing)),
        )

    def _fail(
        self, result: RunResult, message: str, started: float, quality: Any = None
    ) -> RunResult:
        logger.error(message)
        result.errors.append(message)
        result.status = "failed"
        try:
            self.postgres.finish_run(
                result.run_id,
                finished_at=datetime.now(UTC),
                status="failed",
                vehicles_raw=getattr(quality, "raw_count", None),
                error_message=message[:2000],
            )
        except Exception as exc:  # noqa: BLE001
            logger.error("Impossible de journaliser l'échec : %s", exc)
        metrics.RUNS.labels("failed").inc()
        metrics.RUN_DURATION.observe(time.monotonic() - started)
        return result
