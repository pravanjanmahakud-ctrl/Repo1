"""Deterministic fundamental metrics computed in Python (Claude never calculates).

Label lookups use aliases because Screener's row names differ between companies and between
financial and non-financial layouts. Missing inputs yield None, never a guess.
"""
from __future__ import annotations

import hashlib
import json
from typing import Any

ALIASES = {
    "sales": ("Sales", "Revenue", "Revenue from Operations", "Total Revenue"),
    "op_profit": ("Operating Profit", "Financing Profit"),
    "opm": ("OPM %", "Financing Margin %"),
    "other_income": ("Other Income",),
    "interest": ("Interest",),
    "pbt": ("Profit before tax",),
    "net_profit": ("Net Profit",),
    "cfo": ("Cash from Operating Activity", "Cash from Operating Activities"),
    "borrowings": ("Borrowings", "Borrowing"),
    "equity_cap": ("Equity Capital", "Share Capital"),
    "reserves": ("Reserves",),
    "total_assets": ("Total Assets", "Total Liabilities"),
    "debtor_days": ("Debtor Days",),
    "roce": ("ROCE %",),
    "roe": ("ROE %",),
    "promoters": ("Promoters",),
    "fiis": ("FIIs",),
    "diis": ("DIIs",),
    "gnpa": ("Gross NPA %",),
    "nnpa": ("Net NPA %",),
}


def _row(payload: dict[str, Any], section: str, key: str) -> list[float | None]:
    rows = (payload.get(section) or {}).get("rows") or {}
    for alias in ALIASES[key]:
        for label, vals in rows.items():
            if label.lower() == alias.lower():
                return vals
    return []


def _last(vals: list[float | None], k: int = 1) -> float | None:
    v = [x for x in vals if x is not None]
    return v[-k] if len(v) >= k else None


def _growth(cur: float | None, prev: float | None) -> float | None:
    if cur is None or prev is None or prev == 0:
        return None
    return (cur - prev) / abs(prev) * 100.0


def _yoy_q(vals: list[float | None], offset: int = 0) -> float | None:
    """Quarter YoY growth: last (minus offset) vs four quarters earlier."""
    n = len(vals)
    i = n - 1 - offset
    if i - 4 < 0:
        return None
    return _growth(vals[i], vals[i - 4])


def _r(x: float | None, nd: int = 2) -> float | None:
    return None if x is None else round(float(x), nd)


def compute_metrics(payload: dict[str, Any] | None, is_financial: bool) -> dict[str, Any]:
    if not payload:
        return {"available": False}
    q_periods = (payload.get("quarters") or {}).get("periods") or []
    m: dict[str, Any] = {"available": True, "segment": "FINANCIAL" if is_financial else "NON_FINANCIAL",
                         "quarter_end": q_periods[-1] if q_periods else None}
    sales_q = _row(payload, "quarters", "sales")
    np_q = _row(payload, "quarters", "net_profit")
    opm_q = _row(payload, "quarters", "opm")
    m["sales_growth_yoy_pct"] = _r(_yoy_q(sales_q))
    m["sales_growth_qoq_pct"] = _r(_growth(_last(sales_q), _last(sales_q, 2)))
    m["pat_growth_yoy_pct"] = _r(_yoy_q(np_q))
    m["sales_growth_yoy_prev_q_pct"] = _r(_yoy_q(sales_q, 1))
    m["pat_growth_yoy_prev_q_pct"] = _r(_yoy_q(np_q, 1))
    if m["sales_growth_yoy_pct"] is not None and m["sales_growth_yoy_prev_q_pct"] is not None:
        m["sales_growth_accelerating"] = m["sales_growth_yoy_pct"] > m["sales_growth_yoy_prev_q_pct"]
    opm_valid = [x for x in opm_q if x is not None][-4:]
    m["opm_last4_pct"] = opm_valid or None
    m["opm_trend_pp"] = _r(opm_valid[-1] - opm_valid[0]) if len(opm_valid) >= 2 else None

    sh = "shareholding"
    prom = [x for x in _row(payload, sh, "promoters") if x is not None]
    m["promoter_holding_pct"] = _r(prom[-1]) if prom else None
    m["promoter_change_qoq_pp"] = _r(prom[-1] - prom[-2]) if len(prom) >= 2 else None
    fii = [x for x in _row(payload, sh, "fiis") if x is not None]
    dii = [x for x in _row(payload, sh, "diis") if x is not None]
    m["fii_change_qoq_pp"] = _r(fii[-1] - fii[-2]) if len(fii) >= 2 else None
    m["dii_change_qoq_pp"] = _r(dii[-1] - dii[-2]) if len(dii) >= 2 else None
    pledge = None
    for sec in ("shareholding", "top_ratios"):
        src = payload.get(sec) or {}
        items = src.get("rows", {}).items() if sec == "shareholding" else src.items()
        for label, val in items:
            if "pledge" in label.lower():
                pledge = val[-1] if isinstance(val, list) and val else (val if not isinstance(val, list) else None)
                prev = val[-2] if isinstance(val, list) and len(val) >= 2 else None
                m["pledge_change_qoq_pp"] = _r(pledge - prev) if pledge is not None and prev is not None else None
    m["pledge_pct"] = _r(pledge)

    roe_ratio = _last(_row(payload, "ratios", "roe"))
    top = payload.get("top_ratios") or {}
    m["roe_pct"] = _r(roe_ratio if roe_ratio is not None else top.get("ROE"))
    np_a = _row(payload, "profit_loss", "net_profit")
    eq = [(a or 0) + (b or 0) if (a is not None or b is not None) else None
          for a, b in zip(_row(payload, "balance_sheet", "equity_cap"), _row(payload, "balance_sheet", "reserves"))]

    if is_financial:
        sales = _row(payload, "quarters", "sales")
        intr = _row(payload, "quarters", "interest")
        nii = [s - i if s is not None and i is not None else None for s, i in zip(sales, intr)]
        m["nii_growth_yoy_pct"] = _r(_yoy_q(nii))
        m["financing_margin_pct"] = _r(_last(opm_q))
        gn = [x for x in _row(payload, "quarters", "gnpa") if x is not None]
        nn = [x for x in _row(payload, "quarters", "nnpa") if x is not None]
        m["gnpa_pct"] = _r(gn[-1]) if gn else None
        m["nnpa_pct"] = _r(nn[-1]) if nn else None
        m["gnpa_rising_2q"] = (len(gn) >= 3 and gn[-1] > gn[-2] > gn[-3]) if gn else None
        ta = _last(_row(payload, "balance_sheet", "total_assets"))
        m["roa_pct"] = _r(_last(np_a) / ta * 100) if _last(np_a) is not None and ta else None
        m["car_pct"] = None  # not available from Screener's default tables
    else:
        cfo = [x for x in _row(payload, "cash_flow", "cfo")]
        pairs = [(c, p) for c, p in zip(cfo[-3:], np_a[-3:]) if c is not None and p is not None]
        if len(pairs) == 3 and sum(p for _, p in pairs) > 0:
            m["cfo_pat_3y"] = _r(sum(c for c, _ in pairs) / sum(p for _, p in pairs))
        else:
            m["cfo_pat_3y"] = None
        sales_a = _row(payload, "profit_loss", "sales")
        dd = _row(payload, "ratios", "debtor_days")
        recv = [d * s / 365 if d is not None and s is not None else None for d, s in zip(dd[-2:], sales_a[-2:])] \
            if len(dd) >= 2 and len(sales_a) >= 2 else []
        rg = _growth(recv[-1], recv[-2]) if len(recv) == 2 else None
        sg = _growth(_last(sales_a), _last(sales_a, 2))
        m["receivables_growth_pct"] = _r(rg)
        m["sales_growth_annual_pct"] = _r(sg)
        m["receivables_minus_sales_growth_pp"] = _r(rg - sg) if rg is not None and sg is not None else None
        m["roce_pct"] = _r(_last(_row(payload, "ratios", "roce")) or top.get("ROCE"))
        borrow = _last(_row(payload, "balance_sheet", "borrowings"))
        equity = _last([x for x in eq if x is not None]) if eq else None
        m["debt_equity"] = _r(borrow / equity) if borrow is not None and equity else None
        pbt_a = _last(_row(payload, "profit_loss", "pbt"))
        int_a = _last(_row(payload, "profit_loss", "interest"))
        m["interest_coverage"] = _r((pbt_a + int_a) / int_a) if pbt_a is not None and int_a else None
        oi = _last(_row(payload, "profit_loss", "other_income"))
        m["other_income_to_pbt"] = _r(oi / pbt_a) if oi is not None and pbt_a and pbt_a > 0 else None
    return m


METRIC_KEYS_FIN = ("sales_growth_yoy_pct", "pat_growth_yoy_pct", "nii_growth_yoy_pct", "financing_margin_pct",
                   "gnpa_pct", "nnpa_pct", "roa_pct", "roe_pct", "car_pct", "promoter_holding_pct", "pledge_pct")
METRIC_KEYS_NONFIN = ("sales_growth_yoy_pct", "sales_growth_qoq_pct", "opm_trend_pp", "pat_growth_yoy_pct",
                      "cfo_pat_3y", "receivables_minus_sales_growth_pp", "roce_pct", "roe_pct", "debt_equity",
                      "interest_coverage", "other_income_to_pbt", "promoter_holding_pct",
                      "promoter_change_qoq_pp", "pledge_pct", "fii_change_qoq_pp", "dii_change_qoq_pp")


def missing_fraction(m: dict[str, Any]) -> float:
    keys = METRIC_KEYS_FIN if m.get("segment") == "FINANCIAL" else METRIC_KEYS_NONFIN
    return sum(1 for k in keys if m.get(k) is None) / len(keys)


def metrics_hash(m: dict[str, Any]) -> str:
    return hashlib.sha256(json.dumps(m, sort_keys=True, default=str).encode()).hexdigest()[:16]
