"""IP geolocation, offline/online city search and timezone lookup.

Everything degrades gracefully offline: the bundled city list and
``timezonefinder`` (offline polygon data) need no network.
"""

from __future__ import annotations

import json
import urllib.parse
import urllib.request
from dataclasses import dataclass
from functools import lru_cache
from zoneinfo import ZoneInfo, available_timezones

from ..astro.hora import Location
from ..data.paths import resource_dir

USER_AGENT = "HoraTrader/1.0 (desktop app)"
DEFAULT_TZ = "Asia/Kolkata"


@dataclass(frozen=True)
class CityResult:
    name: str
    country: str
    lat: float
    lon: float
    tz: str

    def to_location(self) -> Location:
        return Location(self.name, self.lat, self.lon, self.tz)

    def label(self) -> str:
        return f"{self.name}, {self.country}  ({self.lat:.3f}, {self.lon:.3f}, {self.tz})"


def _get_json(url: str, timeout: float = 4.0) -> dict | list:
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(req, timeout=timeout) as r:  # noqa: S310 - fixed https URLs
        return json.loads(r.read().decode("utf-8"))


def valid_tz(tz: str | None) -> bool:
    if not tz:
        return False
    try:
        ZoneInfo(tz)
        return True
    except Exception:  # noqa: BLE001
        return False


@lru_cache(maxsize=1)
def _tzfinder():
    try:
        from timezonefinder import TimezoneFinder

        return TimezoneFinder()
    except Exception:  # noqa: BLE001
        return None


def timezone_for(lat: float, lon: float) -> str:
    """Offline timezone lookup for coordinates; defaults to Asia/Kolkata."""
    tf = _tzfinder()
    if tf is not None:
        try:
            tz = tf.timezone_at(lat=lat, lng=lon)
            if valid_tz(tz):
                return tz  # type: ignore[return-value]
        except Exception:  # noqa: BLE001
            pass
    return DEFAULT_TZ


def detect_by_ip(timeout: float = 4.0) -> Location | None:
    """Approximate location from the public IP (tries several free services)."""
    providers = (
        ("https://ipapi.co/json/", "city", "latitude", "longitude", "timezone"),
        ("https://ipwho.is/", "city", "latitude", "longitude", None),
        ("http://ip-api.com/json/", "city", "lat", "lon", "timezone"),
    )
    for url, k_city, k_lat, k_lon, k_tz in providers:
        try:
            d = _get_json(url, timeout)
            if not isinstance(d, dict) or d.get(k_lat) is None:
                continue
            lat, lon = float(d[k_lat]), float(d[k_lon])
            tz = d.get(k_tz) if k_tz else None
            if isinstance(tz, dict):
                tz = tz.get("id")
            if not valid_tz(tz):
                tz = timezone_for(lat, lon)
            return Location(str(d.get(k_city) or "Detected location"), lat, lon, tz)
        except Exception:  # noqa: BLE001 - try the next provider
            continue
    return None


@lru_cache(maxsize=1)
def bundled_cities() -> tuple[CityResult, ...]:
    raw = json.loads((resource_dir() / "cities.json").read_text(encoding="utf-8"))
    return tuple(CityResult(c["name"], c["country"], c["lat"], c["lon"], c["tz"]) for c in raw)


def search_offline(query: str, limit: int = 20) -> list[CityResult]:
    q = query.strip().lower()
    if not q:
        return []
    starts = [c for c in bundled_cities() if c.name.lower().startswith(q)]
    contains = [c for c in bundled_cities() if q in c.name.lower() and c not in starts]
    return (starts + contains)[:limit]


def search_online(query: str, limit: int = 10, timeout: float = 6.0) -> list[CityResult]:
    """Search OpenStreetMap Nominatim (needs internet; usage policy: light use)."""
    url = "https://nominatim.openstreetmap.org/search?" + urllib.parse.urlencode(
        {"q": query, "format": "json", "limit": limit, "addressdetails": 1}
    )
    out: list[CityResult] = []
    try:
        for r in _get_json(url, timeout):  # type: ignore[union-attr]
            lat, lon = float(r["lat"]), float(r["lon"])
            addr = r.get("address", {})
            name = (addr.get("city") or addr.get("town") or addr.get("village")
                    or r.get("display_name", query).split(",")[0])
            out.append(CityResult(name, (addr.get("country_code") or "").upper(),
                                  lat, lon, timezone_for(lat, lon)))
    except Exception:  # noqa: BLE001
        return []
    return out


def search_cities(query: str, online: bool = True) -> list[CityResult]:
    """Offline matches first, then online results (de-duplicated)."""
    res = search_offline(query)
    if online and len(res) < 5:
        seen = {(round(c.lat, 1), round(c.lon, 1)) for c in res}
        for c in search_online(query):
            if (round(c.lat, 1), round(c.lon, 1)) not in seen:
                res.append(c)
    return res


def all_timezones() -> list[str]:
    try:
        return sorted(available_timezones())
    except Exception:  # noqa: BLE001
        return [DEFAULT_TZ, "UTC"]
