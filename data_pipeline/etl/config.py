from __future__ import annotations

from functools import lru_cache

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class EtlSettings(BaseSettings):
    model_config = SettingsConfigDict(extra="ignore")

    app_version: str = Field(default="dev", alias="APP_VERSION")
    log_level: str = Field(default="INFO", alias="LOG_LEVEL")
    interval_seconds: int = Field(default=300, ge=30, alias="ETL_INTERVAL_SECONDS")
    metrics_port: int = Field(default=9100, alias="ETL_METRICS_PORT")
    dott_discovery_url: str = Field(
        default="https://gbfs.api.ridedott.com/public/v2/paris/gbfs.json",
        alias="DOTT_GBFS_DISCOVERY_URL",
    )
    weather_url: str = Field(default="https://api.open-meteo.com/v1/forecast", alias="WEATHER_URL")
    weather_latitude: float = Field(default=48.8566, alias="WEATHER_LATITUDE")
    weather_longitude: float = Field(default=2.3522, alias="WEATHER_LONGITUDE")
    http_timeout_seconds: float = Field(default=20, alias="HTTP_TIMEOUT_SECONDS")
    http_max_retries: int = Field(default=3, ge=0, alias="HTTP_MAX_RETRIES")
    #: Au-delà de cette ancienneté, une remontée est marquée « obsolète ».
    stale_after_minutes: int = Field(default=60, alias="ETL_STALE_AFTER_MINUTES")
    #: Fréquence de rafraîchissement des référentiels (stations, zones, tarifs).
    reference_refresh_minutes: int = Field(default=60, ge=1, alias="ETL_REFERENCE_REFRESH_MINUTES")


@lru_cache
def get_settings() -> EtlSettings:
    return EtlSettings()
