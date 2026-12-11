from math import ceil
from typing import NamedTuple


class Charge(NamedTuple):
    total: float
    fine: int


def parking_charge(duration_seconds, hourly_rate, *, premium):
    hours = max(1, duration_seconds / 3600)
    if premium:
        fine = max(0, ceil((hours - 36) / 24)) * 500
        return Charge(round(min(hours, 24) * hourly_rate + fine, 2), fine)
    overtime = max(0, ceil((hours - 8) / 24)) * 100
    return Charge(round(min(hours, 8) * hourly_rate + overtime, 2), 0)
