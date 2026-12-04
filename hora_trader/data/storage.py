"""Local JSON persistence for settings and the birth profile. No login needed."""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field, fields
from datetime import datetime
from enum import StrEnum
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

from ..astro.hora import Location
from .paths import user_data_dir


def _read(path: Path) -> dict[str, Any]:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def _write(path: Path, data: dict[str, Any]) -> None:
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")
    tmp.replace(path)


@dataclass
class Settings:
    """User preferences."""

    location_name: str = "Mumbai"
    lat: float = 19.0760
    lon: float = 72.8777
    tz: str = "Asia/Kolkata"
    auto_detect: bool = True
    notify: bool = True
    notify_minutes: int = 5
    notify_market_only: bool = False
    market_open: str = "09:15"
    market_close: str = "15:30"
    market_tz: str = "Asia/Kolkata"
    clock_24h: bool = True
    minimize_to_tray: bool = True

    @property
    def location(self) -> Location:
        return Location(self.location_name, self.lat, self.lon, self.tz)

    def set_location(self, loc: Location) -> None:
        self.location_name, self.lat, self.lon, self.tz = loc.name, loc.lat, loc.lon, loc.tz

    @classmethod
    def load(cls, path: Path | None = None) -> "Settings":
        raw = _read(path or user_data_dir() / "settings.json")
        known = {f.name for f in fields(cls)}
        return cls(**{k: v for k, v in raw.items() if k in known})

    def save(self, path: Path | None = None) -> None:
        _write(path or user_data_dir() / "settings.json", asdict(self))


class ProfileStatus(StrEnum):
    """Derived status of the personal Dasha layer."""

    MISSING = "No birth profile yet"
    ERROR = "Profile could not be computed"
    READY = "Profile ready"


@dataclass
class BirthProfile:
    """Saved birth details for the personal Dasha layer."""

    name: str = ""
    birth_date: str = ""    # YYYY-MM-DD
    birth_time: str = ""    # HH:MM (24h, local time at birth place)
    place: str = ""
    lat: float = 0.0
    lon: float = 0.0
    tz: str = "Asia/Kolkata"
    extra: dict[str, Any] = field(default_factory=dict)

    @property
    def is_complete(self) -> bool:
        return bool(self.birth_date and self.birth_time and self.tz)

    def birth_datetime(self) -> datetime:
        """Aware local birth datetime."""
        dt = datetime.strptime(f"{self.birth_date} {self.birth_time}", "%Y-%m-%d %H:%M")
        return dt.replace(tzinfo=ZoneInfo(self.tz))

    @classmethod
    def load(cls, path: Path | None = None) -> "BirthProfile | None":
        raw = _read(path or user_data_dir() / "profile.json")
        if not raw:
            return None
        known = {f.name for f in fields(cls)}
        return cls(**{k: v for k, v in raw.items() if k in known})

    def save(self, path: Path | None = None) -> None:
        _write(path or user_data_dir() / "profile.json", asdict(self))
