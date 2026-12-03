"""Tests for Vimshottari dasha, chart dignities, relations and harmony."""

from __future__ import annotations

from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from hora_trader.astro.chart import Dignity, compute_chart, dignity
from hora_trader.astro.dasha import DASHA_YEARS, dasha_at, mahadashas, moon_nakshatra
from hora_trader.astro.ephemeris import GeoPos
from hora_trader.astro.planets import Planet, Relation, natural_relation
from hora_trader.market.harmony import compute_harmony

IST = ZoneInfo("Asia/Kolkata")


def test_total_years() -> None:
    assert sum(DASHA_YEARS.values()) == 120


def test_nakshatra_lords() -> None:
    assert moon_nakshatra(0.1).lord == Planet.KETU          # Ashwini
    assert moon_nakshatra(13.4).lord == Planet.VENUS        # Bharani
    assert moon_nakshatra(359.9).name == "Revati"
    assert moon_nakshatra(359.9).lord == Planet.MERCURY
    assert moon_nakshatra(45.0).name == "Rohini" and moon_nakshatra(45.0).lord == Planet.MOON


def test_balance_of_dasha() -> None:
    birth = datetime(2000, 1, 1, 12, 0, tzinfo=IST)
    # Moon exactly at the middle of Ashwini → half of Ketu's 7 years remain.
    mds = mahadashas(birth, 360 / 27 / 2)
    assert mds[0].lord == Planet.KETU
    remaining = (mds[0].end - birth).days / 365.25
    assert abs(remaining - 3.5) < 0.01
    assert mds[1].lord == Planet.VENUS


def test_sub_periods_partition() -> None:
    birth = datetime(1990, 5, 17, 6, 30, tzinfo=IST)
    md = mahadashas(birth, 123.4)[1]
    subs = md.sub_periods()
    assert subs[0].lord == md.lord and len(subs) == 9
    assert subs[0].start == md.start and subs[-1].end == md.end
    st = dasha_at(birth, 123.4, md.start + timedelta(days=100))
    assert st.mahadasha.lord == md.lord and st.antardasha.lord == md.lord


def test_dignities_and_relations() -> None:
    assert dignity(Planet.SUN, 0) == Dignity.EXALTED
    assert dignity(Planet.SUN, 6) == Dignity.DEBILITATED
    assert dignity(Planet.JUPITER, 8) == Dignity.MOOLATRIKONA
    assert dignity(Planet.SATURN, 9) == Dignity.OWN
    assert natural_relation(Planet.SUN, Planet.SATURN) == Relation.ENEMY
    assert natural_relation(Planet.MOON, Planet.MERCURY) == Relation.FRIEND
    assert natural_relation(Planet.MERCURY, Planet.MOON) == Relation.ENEMY
    assert natural_relation(Planet.RAHU, Planet.VENUS) == Relation.FRIEND  # Rahu as Saturn
    assert natural_relation(Planet.JUPITER, Planet.JUPITER) == Relation.SAME


def test_chart_and_harmony_bounds() -> None:
    birth = datetime(1985, 8, 15, 10, 30, tzinfo=IST)
    chart = compute_chart(birth, GeoPos(19.076, 72.8777))
    assert all(1 <= p.house <= 12 for p in chart.placements.values())
    k = chart.placements[Planet.KETU].longitude
    r = chart.placements[Planet.RAHU].longitude
    assert abs(((k - r) % 360) - 180) < 1e-6
    state = dasha_at(birth, chart.moon_longitude, datetime(2026, 12, 3, 10, 0, tzinfo=IST))
    for p in (Planet.SUN, Planet.MOON, Planet.MARS, Planet.MERCURY,
              Planet.JUPITER, Planet.VENUS, Planet.SATURN):
        h = compute_harmony(p, state, chart)
        assert 0 <= h.score <= 100
        assert round(sum(c.points for c in h.components)) == h.score
