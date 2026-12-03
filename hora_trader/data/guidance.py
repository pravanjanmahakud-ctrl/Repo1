"""Loading and saving the editable Hora guidance JSON."""

from __future__ import annotations

import json
import shutil
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from ..astro.planets import HORA_PLANETS, Planet
from .paths import resource_dir, user_data_dir

DEFAULT_FILE = "hora_guidance.json"


@dataclass(frozen=True)
class Mantra:
    type: str
    devanagari: str
    transliteration: str
    gayatri_devanagari: str
    gayatri_transliteration: str
    count: int
    count_options: tuple[int, ...]
    audio_file: str


@dataclass(frozen=True)
class MarketTone:
    entries: str   # supportive | neutral | cautious
    bias: str
    note: str


@dataclass(frozen=True)
class PlanetGuidance:
    planet: Planet
    nature: str
    nature_note: str
    do: tuple[str, ...]
    dont: tuple[str, ...]
    mantra: Mantra
    sectors: tuple[str, ...]
    tone: MarketTone


def default_path() -> Path:
    return resource_dir() / DEFAULT_FILE


def user_path() -> Path:
    """The user's editable copy (created from the defaults on first use)."""
    p = user_data_dir() / DEFAULT_FILE
    if not p.exists():
        shutil.copyfile(default_path(), p)
    return p


def reset_to_defaults() -> None:
    shutil.copyfile(default_path(), user_data_dir() / DEFAULT_FILE)


def _parse(raw: dict[str, Any], fallback: dict[str, Any]) -> dict[Planet, PlanetGuidance]:
    out: dict[Planet, PlanetGuidance] = {}
    for p in HORA_PLANETS:
        d = {**fallback["planets"][p.value], **raw.get("planets", {}).get(p.value, {})}
        m = {**fallback["planets"][p.value]["mantra"], **d.get("mantra", {})}
        t = {**fallback["planets"][p.value]["market_tone"], **d.get("market_tone", {})}
        out[p] = PlanetGuidance(
            planet=p,
            nature=str(d["nature"]),
            nature_note=str(d.get("nature_note", "")),
            do=tuple(d["do"]),
            dont=tuple(d["dont"]),
            mantra=Mantra(
                m.get("type", "Beeja"), m["devanagari"], m["transliteration"],
                m.get("gayatri_devanagari", ""), m.get("gayatri_transliteration", ""),
                int(m.get("count", 108)), tuple(int(x) for x in m.get("count_options", [11, 21, 108])),
                str(m.get("audio_file", "")),
            ),
            sectors=tuple(d["sectors"]),
            tone=MarketTone(str(t["entries"]).lower(), t["bias"], t["note"]),
        )
    return out


def node_sectors(path: Path | None = None) -> dict[Planet, tuple[str, ...]]:
    """Sectors for Rahu / Ketu (used only when they run as Dasha lords)."""
    fallback = json.loads(default_path().read_text(encoding="utf-8")).get("nodes", {})
    try:
        raw = json.loads((path or user_path()).read_text(encoding="utf-8")).get("nodes", {})
    except (OSError, ValueError):
        raw = {}
    out: dict[Planet, tuple[str, ...]] = {}
    for p in (Planet.RAHU, Planet.KETU):
        d = raw.get(p.value) or fallback.get(p.value) or {}
        out[p] = tuple(d.get("sectors", []))
    return out


def load_guidance(path: Path | None = None) -> dict[Planet, PlanetGuidance]:
    """Load guidance, merging the user file over the bundled defaults.

    A malformed user file falls back to defaults rather than crashing.
    """
    fallback = json.loads(default_path().read_text(encoding="utf-8"))
    try:
        raw = json.loads((path or user_path()).read_text(encoding="utf-8"))
        return _parse(raw, fallback)
    except (OSError, ValueError, KeyError, TypeError):
        return _parse(fallback, fallback)


def save_sectors(sectors: dict[Planet, list[str]], path: Path | None = None) -> None:
    """Persist edited sector lists into the user guidance file."""
    p = path or user_path()
    raw = json.loads(p.read_text(encoding="utf-8"))
    for planet, items in sectors.items():
        section = "nodes" if planet in (Planet.RAHU, Planet.KETU) else "planets"
        raw.setdefault(section, {}).setdefault(planet.value, {})["sectors"] = items
    p.write_text(json.dumps(raw, indent=2, ensure_ascii=False), encoding="utf-8")
