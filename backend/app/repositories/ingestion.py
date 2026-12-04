from __future__ import annotations

from typing import Any

from sqlalchemy import select
from sqlalchemy.engine import Engine

from app.timeutils import as_utc
from mobility_common.db.schema import ingestion_runs as ir


def _clean(row: Any) -> dict[str, Any]:
    data = dict(row._mapping)
    data["started_at"] = as_utc(data["started_at"])
    data["finished_at"] = as_utc(data["finished_at"])
    return data


class IngestionRepository:
    def __init__(self, engine: Engine) -> None:
        self.engine = engine

    def runs(self, limit: int = 20) -> list[dict[str, Any]]:
        with self.engine.connect() as conn:
            rows = conn.execute(select(ir).order_by(ir.c.started_at.desc()).limit(limit)).all()
        return [_clean(r) for r in rows]

    def latest_success(self) -> dict[str, Any] | None:
        with self.engine.connect() as conn:
            row = conn.execute(
                select(ir)
                .where(ir.c.status.in_(("success", "partial")))
                .order_by(ir.c.started_at.desc())
                .limit(1)
            ).first()
        return _clean(row) if row else None
