"""Deterministic fundamental/forensic vetoes. Run before (and independent of) Claude.

VETO removes the trade card. WARN is shown but does not remove it. A missing metric produces
an INFO note, never a veto: unknown is not the same as bad, but it is shown.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Any

from swing.config import VetoConfig


@dataclass(frozen=True)
class VetoFinding:
    rule: str
    severity: str         # VETO / WARN / INFO
    message: str
    value: float | None = None
    threshold: float | None = None

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def _check_max(findings: list[VetoFinding], rule: str, value: float | None, limit: float,
               cfg: VetoConfig, fmt: str, missing_ok: bool = True) -> None:
    if value is None:
        if not missing_ok:
            findings.append(VetoFinding(rule, "INFO", f"{rule}: data unavailable - check manually"))
        return
    if value > limit:
        findings.append(VetoFinding(rule, "VETO", fmt.format(v=value, t=limit), value, limit))
    elif value > limit * (1 - cfg.borderline_fraction):
        findings.append(VetoFinding(rule, "WARN", "Borderline: " + fmt.format(v=value, t=limit), value, limit))


def _check_min(findings: list[VetoFinding], rule: str, value: float | None, limit: float,
               cfg: VetoConfig, fmt: str) -> None:
    if value is None:
        return
    if value < limit:
        findings.append(VetoFinding(rule, "VETO", fmt.format(v=value, t=limit), value, limit))
    elif value < limit * (1 + cfg.borderline_fraction):
        findings.append(VetoFinding(rule, "WARN", "Borderline: " + fmt.format(v=value, t=limit), value, limit))


def evaluate_vetoes(m: dict[str, Any], cfg: VetoConfig, industry: str = "",
                    announcements: list[str] | None = None) -> list[VetoFinding]:
    f: list[VetoFinding] = []
    if not m.get("available"):
        f.append(VetoFinding("fundamentals", "WARN", "Fundamentals unavailable: no fundamental screen applied"))
    else:
        _check_max(f, "pledge", m.get("pledge_pct"), cfg.max_pledge_pct, cfg,
                   "Promoter pledge {v:.1f}% > {t:.0f}%", missing_ok=False)
        _check_max(f, "pledge_increase", m.get("pledge_change_qoq_pp"), cfg.max_pledge_increase_pp, cfg,
                   "Pledge up {v:.1f} pp QoQ (> {t:.0f} pp)")
        drop = m.get("promoter_change_qoq_pp")
        _check_max(f, "promoter_selling", -drop if drop is not None else None, cfg.max_promoter_drop_pp, cfg,
                   "Promoter holding down {v:.1f} pp QoQ (> {t:.0f} pp)")
        if m.get("segment") == "FINANCIAL":
            if m.get("gnpa_rising_2q") and (m.get("car_pct") is None or m["car_pct"] < cfg.min_car_pct):
                car = m.get("car_pct")
                sev = "VETO" if car is not None else "WARN"
                f.append(VetoFinding("asset_quality", sev,
                                     "GNPA rising 2 consecutive quarters" +
                                     (f" with CAR {car:.1f}% < {cfg.min_car_pct:.0f}%" if car is not None
                                      else " (CAR unavailable - check manually)")))
        else:
            _check_min(f, "cash_conversion", m.get("cfo_pat_3y"), cfg.min_cfo_pat_3y, cfg,
                       "3-year CFO/PAT {v:.2f} < {t:.2f} (profits not converting to cash)")
            _check_max(f, "receivables", m.get("receivables_minus_sales_growth_pp"), cfg.max_receivable_excess_pp,
                       cfg, "Receivables growing {v:.0f} pp faster than sales (> {t:.0f} pp)")
            if industry not in cfg.debt_equity_exempt_industries:
                _check_max(f, "leverage", m.get("debt_equity"), cfg.max_debt_equity, cfg,
                           "Debt/Equity {v:.2f} > {t:.2f}")
            _check_min(f, "interest_coverage", m.get("interest_coverage"), cfg.min_interest_coverage, cfg,
                       "Interest coverage {v:.1f}x < {t:.1f}x")
            _check_max(f, "other_income", m.get("other_income_to_pbt"), cfg.max_other_income_pbt, cfg,
                       "Other income is {v:.0%} of PBT (> {t:.0%})")
    for a in announcements or []:
        low = a.lower()
        hard = next((k for k in cfg.hard_veto_keywords if k in low), None)
        soft = next((k for k in cfg.red_flag_keywords if k in low), None)
        if hard:
            f.append(VetoFinding("announcement", "VETO", f"Announcement: {a[:160]}"))
        elif soft:
            f.append(VetoFinding("announcement", "WARN", f"Announcement mentions '{soft}': {a[:160]}"))
    return f


def is_vetoed(findings: list[VetoFinding]) -> bool:
    return any(x.severity == "VETO" for x in findings)
