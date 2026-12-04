"""Création du moteur SQLAlchemy et du schéma PostgreSQL."""

from __future__ import annotations

from sqlalchemy import create_engine
from sqlalchemy.engine import Engine

from mobility_common.db.schema import metadata
from mobility_common.settings import PostgresSettings


def make_engine(settings: PostgresSettings) -> Engine:
    url = settings.url
    kwargs: dict = {"future": True}
    if url.startswith("postgresql"):
        kwargs.update(pool_pre_ping=True, pool_size=5, max_overflow=5, pool_recycle=1800)
    return create_engine(url, **kwargs)


def ensure_schema(engine: Engine) -> None:
    """Crée les tables manquantes (idempotent)."""
    metadata.create_all(engine, checkfirst=True)
