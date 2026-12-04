"""Configuration partagée, lue depuis les variables d'environnement (12-factor)."""

from __future__ import annotations

from functools import lru_cache
from urllib.parse import quote_plus

from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class PostgresSettings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="POSTGRES_", extra="ignore")

    host: str = "localhost"
    port: int = 5432
    db: str = "mobility"
    user: str = "mobility"
    password: SecretStr = SecretStr("")
    #: Permet de surcharger complètement l'URL (ex. SQLite pour les tests).
    url_override: str | None = Field(default=None, alias="DATABASE_URL")

    @property
    def url(self) -> str:
        if self.url_override:
            return self.url_override
        pwd = quote_plus(self.password.get_secret_value())
        return f"postgresql+psycopg://{self.user}:{pwd}@{self.host}:{self.port}/{self.db}"


class CassandraSettings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="CASSANDRA_", extra="ignore")

    enabled: bool = True
    contact_points: str = "localhost"
    port: int = 9042
    keyspace: str = "mobility"
    datacenter: str = "datacenter1"
    replication_factor: int = Field(default=1, ge=1, le=5)
    write_consistency: str = "QUORUM"
    read_consistency: str = "ONE"
    history_ttl_seconds: int = 3 * 24 * 3600
    username: str | None = None
    password: SecretStr | None = None
    connect_timeout_seconds: float = 10.0

    @property
    def hosts(self) -> list[str]:
        return [h.strip() for h in self.contact_points.split(",") if h.strip()]


@lru_cache
def get_postgres_settings() -> PostgresSettings:
    return PostgresSettings()


@lru_cache
def get_cassandra_settings() -> CassandraSettings:
    return CassandraSettings()
