"""Export the day's plan to CSV or HTML (HTML is rendered to PDF by Qt)."""

from __future__ import annotations

import csv
import html
from datetime import datetime
from pathlib import Path

from .. import APP_NAME, DISCLAIMER
from ..astro.hora import VedicDay
from ..astro.planets import Planet
from ..data.guidance import PlanetGuidance
from .planner import RATING_COLORS, MarketPlan

TF = "%H:%M:%S"


def _market_overlap(plan: MarketPlan, start: datetime, end: datetime) -> str:
    o = min(end, plan.close) - max(start, plan.open)
    return f"{int(o.total_seconds() // 60)} min" if o.total_seconds() > 0 else ""


def export_csv(path: Path, day: VedicDay, plan: MarketPlan,
               guidance: dict[Planet, PlanetGuidance]) -> None:
    """Write the 24-hora table plus the market windows to a CSV file."""
    with open(path, "w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f)
        w.writerow([APP_NAME, day.civil_date.isoformat(), day.vara, f"Day lord: {day.lord.value}"])
        w.writerow(["Sunrise", day.sunrise.strftime(TF), "Sunset", day.sunset.strftime(TF),
                    "Next sunrise", day.next_sunrise.strftime(TF)])
        w.writerow([])
        w.writerow(["#", "Lord", "Start", "End", "Duration (min)", "Day/Night",
                    "Nature", "Market tone", "Bias", "Market overlap", "Sectors"])
        for h in day.horas:
            g = guidance[h.lord]
            w.writerow([h.index, h.lord.value, h.start.strftime(TF), h.end.strftime(TF),
                        round(h.duration.total_seconds() / 60, 1), "Day" if h.is_day else "Night",
                        g.nature, g.tone.entries, g.tone.bias,
                        _market_overlap(plan, h.start, h.end), "; ".join(g.sectors)])
        w.writerow([])
        w.writerow(["Market windows", plan.market_date.isoformat()])
        w.writerow(["Start", "End", "Lord", "Rating", "Score", "Reason"])
        for mw in plan.windows:
            w.writerow([mw.start.strftime("%H:%M"), mw.end.strftime("%H:%M"),
                        mw.hora.lord.value, mw.rating.upper(), mw.score, mw.reason])
        if plan.dasha_sectors:
            w.writerow([])
            w.writerow(["Sectors favoured by Dasha lords"])
            for lord, secs in plan.dasha_sectors.items():
                w.writerow([lord.value, "; ".join(secs)])
        w.writerow([])
        w.writerow([DISCLAIMER])


def plan_html(day: VedicDay, plan: MarketPlan, guidance: dict[Planet, PlanetGuidance],
              location_name: str, harmony_text: str = "") -> str:
    """Printable HTML for the day's plan."""
    e = html.escape
    rows = []
    for h in day.horas:
        g = guidance[h.lord]
        ov = _market_overlap(plan, h.start, h.end)
        bg = "#FFF4D6" if ov else ("#FFFFFF" if h.is_day else "#F1F3F8")
        rows.append(
            f"<tr style='background:{bg}'><td>{h.index}</td><td>{h.lord.symbol} {e(h.lord.value)}</td>"
            f"<td>{h.start.strftime(TF)}</td><td>{h.end.strftime(TF)}</td>"
            f"<td>{h.duration.total_seconds() / 60:.1f}</td><td>{e(g.tone.entries)}</td>"
            f"<td>{e(ov)}</td><td>{e(', '.join(g.sectors))}</td></tr>")
    win = "".join(
        f"<tr><td style='background:{RATING_COLORS[w.rating]};color:#000'><b>{w.rating.upper()}</b></td>"
        f"<td>{w.start:%H:%M}–{w.end:%H:%M}</td><td>{e(w.hora.lord.value)}</td>"
        f"<td>{w.score}</td><td>{e(w.reason)}</td></tr>" for w in plan.windows)
    best = ", ".join(f"{w.start:%H:%M}–{w.end:%H:%M} ({w.hora.lord.value})" for w in plan.best) or "None"
    avoid = ", ".join(f"{w.start:%H:%M}–{w.end:%H:%M} ({w.hora.lord.value})" for w in plan.avoid) or "None"
    sect = "".join(f"<li><b>{e(l.value)}</b>: {e(', '.join(s))}</li>"
                   for l, s in plan.dasha_sectors.items())
    closed = f"<p><b>{e(plan.closed_reason)}</b></p>" if plan.closed_reason else ""
    harm = (f"<h3>Hora–Dasha Harmony</h3><p style='font-size:8pt'>{e(harmony_text).replace(chr(10), '<br>')}</p>"
            if harmony_text else "")
    return f"""
<html><body style="font-family:'Segoe UI','Nirmala UI',sans-serif;font-size:9pt">
<h2>{APP_NAME} – Day plan for {day.civil_date:%A, %d %b %Y}</h2>
<p>{e(location_name)} · Vara: {e(day.vara)} · Day lord: {e(day.lord.value)}<br>
Sunrise {day.sunrise:%H:%M:%S} · Sunset {day.sunset:%H:%M:%S} · Next sunrise {day.next_sunrise:%H:%M:%S}<br>
Day hora {day.day_hora_length.total_seconds() / 60:.1f} min · Night hora {day.night_hora_length.total_seconds() / 60:.1f} min</p>
{closed}
<h3>Market session {plan.open:%H:%M}–{plan.close:%H:%M}</h3>
<table border="1" cellspacing="0" cellpadding="3" width="100%">
<tr><th>Rating</th><th>Window</th><th>Hora</th><th>Score</th><th>Reason</th></tr>{win}</table>
<p><b>Best windows for entries:</b> {e(best)}<br><b>Windows to avoid:</b> {e(avoid)}</p>
{('<h3>Sectors favoured by Dasha lords</h3><ul>' + sect + '</ul>') if sect else ''}
{harm}
<h3>24-hora table</h3>
<table border="1" cellspacing="0" cellpadding="3" width="100%">
<tr><th>#</th><th>Lord</th><th>Start</th><th>End</th><th>Min</th><th>Tone</th><th>Market</th><th>Sectors</th></tr>
{''.join(rows)}</table>
<p style="color:#A00"><b>{e(DISCLAIMER)}</b></p>
</body></html>"""
