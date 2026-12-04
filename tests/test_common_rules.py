import math

import pytest

from mobility_common.rules import (
    BatteryLevel,
    VehicleStatus,
    battery_level,
    is_available,
    vehicle_status,
)


@pytest.mark.parametrize(
    ("pct", "expected"),
    [
        (0, BatteryLevel.CRITICAL),
        (19.9, BatteryLevel.CRITICAL),
        (20, BatteryLevel.LOW),
        (39.99, BatteryLevel.LOW),
        (40, BatteryLevel.OK),
        (100, BatteryLevel.OK),
        (None, BatteryLevel.UNKNOWN),
        (math.nan, BatteryLevel.UNKNOWN),
    ],
)
def test_battery_level_thresholds(pct, expected):
    assert battery_level(pct) is expected


@pytest.mark.parametrize(
    ("disabled", "reserved", "available", "status"),
    [
        (False, False, True, VehicleStatus.AVAILABLE),
        (True, False, False, VehicleStatus.DISABLED),
        (False, True, False, VehicleStatus.RESERVED),
        (True, True, False, VehicleStatus.DISABLED),
    ],
)
def test_availability_and_status(disabled, reserved, available, status):
    assert is_available(disabled, reserved) is available
    assert vehicle_status(disabled, reserved) is status
