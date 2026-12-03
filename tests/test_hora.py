"""Tests for weekday lords, the sunrise rule and the Chaldean hora sequence."""

from __future__ import annotations

from datetime import date, datetime, timedelta, timezone
from zoneinfo import ZoneInfo

import pytest

from hora_trader.astro.hora import (
    Location, current_hora, hora_sequence, horas_between, horas_from,
    vedic_day, vedic_day_for, weekday_lord,
)
from hora_trader.astro.planets import CHALDEAN_ORDER, Planet

IST = ZoneInfo("Asia/Kolkata")
DELHI = Location("New Delhi", 28.6139, 77.2090, "Asia/Kolkata")
MUMBAI = Location("Mumbai", 19.0760, 72.8777, "Asia/Kolkata")
LONDON = Location("London", 51.5074, -0.1278, "Europe/London")


@pytest.mark.parametrize("d, lord", [
    (date(2026, 11, 30), Planet.MOON),     # Monday
    (date(2026, 12, 1), Planet.MARS),      # Tuesday
    (date(2026, 12, 2), Planet.MERCURY),   # Wednesday
    (date(2026, 12, 3), Planet.JUPITER),   # Thursday
    (date(2026, 12, 4), Planet.VENUS),     # Friday
    (date(2026, 12, 5), Planet.SATURN),    # Saturday
    (date(2026, 12, 6), Planet.SUN),       # Sunday
])
def test_weekday_lords(d: date, lord: Planet) -> None:
    assert weekday_lord(d) == lord
    assert vedic_day(d, DELHI).lord == lord
    assert vedic_day(d, DELHI).horas[0].lord == lord


def test_chaldean_order() -> None:
    assert [p.value for p in CHALDEAN_ORDER] == [
        "Sun", "Venus", "Mercury", "Moon", "Saturn", "Jupiter", "Mars"]
    seq = hora_sequence(Planet.SUN)
    assert seq[:8] == [Planet.SUN, Planet.VENUS, Planet.MERCURY, Planet.MOON,
                       Planet.SATURN, Planet.JUPITER, Planet.MARS, Planet.SUN]


def test_25th_hora_is_next_weekday_lord() -> None:
    """The cycle closes: hora 25 must be the next day's lord for every weekday."""
    for i in range(7):
        d = date(2026, 11, 30) + timedelta(days=i)
        seq = hora_sequence(weekday_lord(d), 25)
        assert seq[24] == weekday_lord(d + timedelta(days=1))


def test_sunrise_delhi_reasonable() -> None:
    day = vedic_day(date(2026, 12, 3), DELHI)
    # Published Delhi sunrise/sunset on 3 Dec ≈ 06:58 / 17:24 IST.
    assert abs((day.sunrise - datetime(2026, 12, 3, 6, 58, tzinfo=IST)).total_seconds()) < 120
    assert abs((day.sunset - datetime(2026, 12, 3, 17, 24, tzinfo=IST)).total_seconds()) < 120
    assert not day.approximate


def test_summer_solstice_mumbai() -> None:
    day = vedic_day(date(2026, 6, 21), MUMBAI)
    # Mumbai ≈ 06:02 sunrise, 19:17 sunset around the June solstice.
    assert abs((day.sunrise - datetime(2026, 6, 21, 6, 2, tzinfo=IST)).total_seconds()) < 180
    assert abs((day.sunset - datetime(2026, 6, 21, 19, 17, tzinfo=IST)).total_seconds()) < 180


def test_before_sunrise_uses_previous_weekday_lord() -> None:
    thursday = date(2026, 12, 3)
    day = vedic_day(thursday, DELHI)
    before = day.sunrise - timedelta(minutes=5)
    after = day.sunrise + timedelta(minutes=5)
    assert vedic_day_for(before, DELHI).lord == Planet.MERCURY  # still Wednesday
    assert vedic_day_for(before, DELHI).civil_date == date(2026, 12, 2)
    assert vedic_day_for(after, DELHI).lord == Planet.JUPITER
    # 3 a.m. Thursday is the 22nd-ish hora of Wednesday's vara.
    h = current_hora(datetime(2026, 12, 3, 3, 0, tzinfo=IST), DELHI)
    assert h.index > 12 and not h.is_day


def test_hora_lengths_unequal_and_contiguous() -> None:
    day = vedic_day(date(2026, 12, 3), DELHI)
    assert len(day.horas) == 24
    assert day.horas[0].start == day.sunrise
    assert day.horas[11].end == day.sunset
    assert day.horas[-1].end == day.next_sunrise
    for a, b in zip(day.horas, day.horas[1:]):
        assert a.end == b.start
    # Winter in the northern hemisphere: day horas shorter than night horas.
    assert day.day_hora_length < timedelta(minutes=60) < day.night_hora_length
    total = sum((h.duration for h in day.horas), timedelta())
    assert total == day.next_sunrise - day.sunrise


def test_horas_from_and_between() -> None:
    t = datetime(2026, 12, 3, 16, 0, tzinfo=IST)
    nxt = horas_from(t, DELHI, 30)
    assert len(nxt) == 30 and nxt[0].contains(t)
    o, c = datetime(2026, 12, 3, 9, 15, tzinfo=IST), datetime(2026, 12, 3, 15, 30, tzinfo=IST)
    hs = horas_between(o, c, DELHI)
    assert hs[0].contains(o) and hs[-1].start < c <= hs[-1].end


def test_dst_zone_contiguous() -> None:
    # Day containing the UK clocks-go-back night (25 Oct 2026).
    day = vedic_day(date(2026, 10, 24), LONDON)
    for a, b in zip(day.horas, day.horas[1:]):
        assert a.end == b.start
    night = day.night_hora_length * 12
    assert abs((day.next_sunrise - day.sunset) - night) < timedelta(seconds=1)
    assert day.next_sunrise.astimezone(timezone.utc) - day.sunrise.astimezone(timezone.utc) > timedelta(hours=24)
