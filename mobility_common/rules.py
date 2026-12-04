"""Règles métier de la plateforme.

Ces règles sont la référence unique utilisée par l'ETL (calcul des colonnes dérivées)
et par l'API (filtres, KPI). Elles sont documentées dans docs/data-pipeline.md.
"""

from __future__ import annotations

import math
from enum import StrEnum

#: Seuil (exclu) en dessous duquel un véhicule est « critique ».
CRITICAL_BATTERY_THRESHOLD = 20.0
#: Seuil (exclu) en dessous duquel un véhicule est « faible ».
LOW_BATTERY_THRESHOLD = 40.0


class BatteryLevel(StrEnum):
    CRITICAL = "critical"
    LOW = "low"
    OK = "ok"
    UNKNOWN = "unknown"


class VehicleStatus(StrEnum):
    AVAILABLE = "available"
    RESERVED = "reserved"
    DISABLED = "disabled"


BATTERY_LEVEL_LABELS = {
    BatteryLevel.CRITICAL: "Critique (< 20 %)",
    BatteryLevel.LOW: "Faible (20–40 %)",
    BatteryLevel.OK: "Correct (≥ 40 %)",
    BatteryLevel.UNKNOWN: "Inconnu",
}

AVAILABILITY_RULE = (
    "Un véhicule est considéré comme « disponible » lorsqu'il n'est ni désactivé "
    "(is_disabled = false) ni réservé (is_reserved = false). Il s'agit d'une estimation "
    "issue du flux GBFS et non d'une garantie de disponibilité commerciale."
)


def battery_level(battery_pct: float | None) -> BatteryLevel:
    """Classe un pourcentage de batterie selon les seuils du cahier des charges."""
    if battery_pct is None or (isinstance(battery_pct, float) and math.isnan(battery_pct)):
        return BatteryLevel.UNKNOWN
    if battery_pct < CRITICAL_BATTERY_THRESHOLD:
        return BatteryLevel.CRITICAL
    if battery_pct < LOW_BATTERY_THRESHOLD:
        return BatteryLevel.LOW
    return BatteryLevel.OK


def is_available(is_disabled: bool, is_reserved: bool) -> bool:
    """Règle de disponibilité simplifiée (voir AVAILABILITY_RULE)."""
    return not is_disabled and not is_reserved


def vehicle_status(is_disabled: bool, is_reserved: bool) -> VehicleStatus:
    """Statut principal ; la désactivation prime sur la réservation."""
    if is_disabled:
        return VehicleStatus.DISABLED
    if is_reserved:
        return VehicleStatus.RESERVED
    return VehicleStatus.AVAILABLE


# ----------------------------------------------------------------------------- zones GBFS
#: Vitesse maximale (km/h, incluse) d'une « zone lente ».
SLOW_ZONE_MAX_KPH = 10.0
#: Vitesse maximale (km/h, incluse) d'une zone « à vitesse réduite ».
REDUCED_ZONE_MAX_KPH = 16.0


class ZoneCategory(StrEnum):
    NO_RIDE = "no_ride"
    STATION_ONLY = "station_only"
    SLOW = "slow"
    REDUCED = "reduced"
    STANDARD = "standard"


ZONE_CATEGORY_LABELS = {
    ZoneCategory.NO_RIDE: "Circulation interdite",
    ZoneCategory.STATION_ONLY: "Stationnement en station uniquement",
    ZoneCategory.SLOW: "Zone lente (≤ 10 km/h)",
    ZoneCategory.REDUCED: "Vitesse réduite (≤ 16 km/h)",
    ZoneCategory.STANDARD: "Vitesse limitée (> 16 km/h)",
}


def zone_category(
    ride_allowed: bool, ride_through_allowed: bool, max_speed_kph: float | None
) -> ZoneCategory:
    """Classe une zone GBFS (geofencing_zones) selon sa règle la plus contraignante.

    - traversée interdite                  -> circulation interdite ;
    - début / fin de trajet interdits      -> stationnement en station uniquement ;
    - sinon, selon la vitesse maximale autorisée.
    """
    if not ride_through_allowed:
        return ZoneCategory.NO_RIDE
    if not ride_allowed:
        return ZoneCategory.STATION_ONLY
    if max_speed_kph is not None and max_speed_kph <= SLOW_ZONE_MAX_KPH:
        return ZoneCategory.SLOW
    if max_speed_kph is not None and max_speed_kph <= REDUCED_ZONE_MAX_KPH:
        return ZoneCategory.REDUCED
    return ZoneCategory.STANDARD
