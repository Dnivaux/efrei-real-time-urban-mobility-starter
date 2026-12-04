from __future__ import annotations

from datetime import datetime
from typing import Any

from sqlalchemy import select
from sqlalchemy.engine import Engine

from app.timeutils import as_utc
from mobility_common.db.schema import weather_observations as wo

COLUMNS = [
    wo.c.observed_at,
    wo.c.temperature_c,
    wo.c.humidity_pct,
    wo.c.precipitation_mm,
    wo.c.wind_speed_kmh,
]


def _clean(row: Any) -> dict[str, Any]:
    data = dict(row._mapping)
    data["observed_at"] = as_utc(data["observed_at"])
    return data


class WeatherRepository:
    def __init__(self, engine: Engine) -> None:
        self.engine = engine

    def latest(self) -> dict[str, Any] | None:
        with self.engine.connect() as conn:
            row = conn.execute(select(*COLUMNS).order_by(wo.c.observed_at.desc()).limit(1)).first()
        return _clean(row) if row else None

    def history(self, since: datetime) -> list[dict[str, Any]]:
        with self.engine.connect() as conn:
            rows = conn.execute(
                select(*COLUMNS).where(wo.c.observed_at >= since).order_by(wo.c.observed_at)
            ).all()
        return [_clean(r) for r in rows]
