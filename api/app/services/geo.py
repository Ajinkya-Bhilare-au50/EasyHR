"""GPS check for "Office" (WFO) punches.

The browser sends the device position with an office punch. The punch counts as verified when it is
within an office's radius. The position comes from the employee's device, so this stops casual
mistakes and dishonesty, not a determined user who fakes their location in the browser.
"""

import math
from dataclasses import dataclass

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..models import OfficeLocation

EARTH_RADIUS_M = 6_371_000
# A reported accuracy of ±N metres means the device could be up to N metres closer than its reading.
# Credit at most this much of it, so a very vague fix (±2 km from Wi-Fi) can't pass as "at the office".
MAX_ACCURACY_CREDIT_M = 100

GPS_MODES = ("off", "flag", "enforce")


def distance_m(lat1: float, lng1: float, lat2: float, lng2: float) -> float:
    """Great-circle (haversine) distance in metres."""
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp, dl = p2 - p1, math.radians(lng2 - lng1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * EARTH_RADIUS_M * math.asin(math.sqrt(a))


@dataclass
class GeoCheck:
    status: str  # verified / outside / unavailable
    latitude: float | None = None
    longitude: float | None = None
    accuracy_m: int | None = None
    office: OfficeLocation | None = None  # the nearest office
    distance_m: int | None = None

    def punch_fields(self) -> dict:
        return {"geo_status": self.status, "latitude": self.latitude, "longitude": self.longitude,
                "accuracy_m": self.accuracy_m, "office_id": self.office.id if self.office else None,
                "distance_m": self.distance_m}


def offices(db: Session) -> list[OfficeLocation]:
    """The current company's offices (the session's tenant filter scopes the query)."""
    return list(db.scalars(select(OfficeLocation).order_by(OfficeLocation.name)))


def check(office_list: list[OfficeLocation], lat: float | None, lng: float | None, accuracy: float | None) -> GeoCheck:
    if lat is None or lng is None:
        return GeoCheck("unavailable")
    acc = None if accuracy is None else max(0, round(accuracy))
    nearest, best = None, math.inf
    for o in office_list:
        d = distance_m(lat, lng, o.latitude, o.longitude)
        if d < best:
            nearest, best = o, d
    credit = min(acc or 0, MAX_ACCURACY_CREDIT_M)
    inside = nearest is not None and best - credit <= nearest.radius_m
    return GeoCheck("verified" if inside else "outside", lat, lng, acc, nearest,
                    None if nearest is None else round(best))


def describe_distance(m: int) -> str:
    return f"{m} m" if m < 1000 else f"{m / 1000:.1f} km"
