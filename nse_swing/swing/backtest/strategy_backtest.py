"""Portfolio-level replay of the full strategy: gate -> filters -> score -> setup -> trade card
-> fills -> management -> exits, with Indian costs and all sizing caps.

The question it answers: does ranking by the L2 score beat picking randomly from the same
filtered, set-up universe under identical rules? If not, the score is not adding value.
"""
from __future__ import annotations

import logging
from dataclasses import dataclass, field, replace

import numpy as np
import pandas as pd

from swing.backtest.metrics import cagr, max_drawdown, trade_stats
from swing.backtest.trade_sim import Order, PositionSim, try_fill
from swing.config import Settings
from swing.data.panel import Panel
from swing.risk.costs import round_trip_costs
from swing.risk.sizing import PortfolioState, plan_trade, size_plans
from swing.signals.stock_factors import SETUP_NAMES, StockSignals, grade_candidates

log = logging.getLogger(__name__)


@dataclass
class _Live:
    sim: PositionSim
    qty: int
    sector: str
    grade: str
    zone: str
    signal_date: pd.Timestamp
    med_turnover: float | None
    realized: float = 0.0
    cost: float = 0.0


@dataclass
class BacktestResult:
    label: str
    equity: pd.Series
    trades: pd.DataFrame
    summary: dict
    by_group: dict[str, pd.DataFrame] = field(default_factory=dict)
    notes: list[str] = field(default_factory=list)


def _candidates(ss: StockSignals, i: int, zone: str, s: Settings, rng: np.random.Generator | None) -> pd.DataFrame:
    row = lambda f: f.iloc[i]  # noqa: E731
    ok = row(ss.passed) & ~row(ss.extended) & (row(ss.setup) > 0) & row(ss.score).notna()
    if not ok.any():
        return pd.DataFrame()
    syms = ok[ok].index
    df = pd.DataFrame({
        "score": row(ss.score)[syms], "rs_pct": row(ss.rs_pct)[syms],
        "tightness": row(ss.tightness)[syms], "setup": row(ss.setup)[syms],
        "trigger": row(ss.trigger)[syms], "stop": row(ss.stop)[syms],
        "limit_low": row(ss.limit_low)[syms], "atr": row(ss.atr14)[syms],
        "validity": row(ss.validity)[syms], "high52": row(ss.high52)[syms],
        "turnover": row(ss.median_turnover)[syms],
    })
    df["grade"] = grade_candidates(df, s.setups)
    if rng is None:
        if zone == "REDUCED":
            df = df[(df["score"] >= 70) & (df["grade"] == "A")]
        return df.sort_values("score", ascending=False)
    return df.iloc[rng.permutation(len(df))]


def run_strategy_backtest(panel: Panel, ss: StockSignals, zones: pd.Series, s: Settings,
                          start: pd.Timestamp | None = None, use_gate: bool = True,
                          random_seed: int | None = None, label: str = "strategy") -> BacktestResult:
    dates = panel.dates
    start_i = 0 if start is None else int(dates.searchsorted(start))
    start_i = max(start_i, s.scanner.min_bars)
    sym_idx = {sym: j for j, sym in enumerate(panel.symbols)}
    O, H, L, C = (x.to_numpy() for x in (panel.open, panel.high, panel.low, panel.close))
    E10, E20 = ss.ema10.to_numpy(), ss.ema20.to_numpy()
    industry = panel.industry
    rng = np.random.default_rng(random_seed) if random_seed is not None else None
    capital0 = s.account.capital_inr
    cash = capital0
    live: list[_Live] = []
    pending: list[tuple[Order, int, str, str, str, float | None]] = []  # order, qty, sector, grade, zone, turnover
    trades: list[dict] = []
    equity = []

    def close_trade(lv: _Live) -> None:
        r_inr = lv.sim.r * lv.qty
        trades.append({
            "symbol": lv.sim.symbol, "setup": lv.sim.setup, "grade": lv.grade, "zone": lv.zone,
            "signal_date": lv.signal_date, "entry_date": lv.sim.entry_date,
            "exit_date": lv.sim.exits[-1].date, "entry": lv.sim.entry, "qty": lv.qty,
            "exit_reason": lv.sim.exit_reason(), "pnl": lv.realized - lv.cost,
            "net_r": (lv.realized - lv.cost) / r_inr if r_inr > 0 else 0.0,
            "held": lv.sim.held})

    for i in range(start_i, len(dates)):
        d = dates[i]
        # 1) manage open positions
        still: list[_Live] = []
        for lv in live:
            j = sym_idx[lv.sim.symbol]
            n_before = len(lv.sim.exits)
            lv.sim.step(d, O[i, j], H[i, j], L[i, j], C[i, j], E10[i, j], E20[i, j])
            for ex in lv.sim.exits[n_before:]:
                q = ex.fraction * lv.qty
                cash += q * ex.price
                lv.realized += q * (ex.price - lv.sim.entry)
                c = round_trip_costs(lv.sim.entry, ex.price, max(1, int(round(q))), s.costs, lv.med_turnover).total
                lv.cost += c
                cash -= c
            if lv.sim.closed:
                close_trade(lv)
            else:
                still.append(lv)
        live = still
        # 2) pending orders
        keep = []
        for order, qty, sector, grade, zone, turn in pending:
            j = sym_idx[order.symbol]
            order.sessions_waited += 1
            status, px = try_fill(order, O[i, j], H[i, j], L[i, j], s.risk.gap_skip_atr)
            if status == "FILL" and px * qty <= cash:
                cash -= px * qty
                sim = PositionSim(order.symbol, d, float(px), order.stop, s.risk, setup=order.setup)
                lv = _Live(sim, qty, sector, grade, zone, order.signal_date, turn)
                n_before = len(sim.exits)
                sim.on_fill_day(d, L[i, j], C[i, j])
                for ex in sim.exits[n_before:]:
                    cash += qty * ex.price
                    lv.realized += qty * (ex.price - sim.entry)
                    c = round_trip_costs(sim.entry, ex.price, qty, s.costs, turn).total
                    lv.cost += c
                    cash -= c
                if sim.closed:
                    close_trade(lv)
                else:
                    live.append(lv)
            elif status == "WAIT" and order.sessions_waited < order.validity:
                keep.append((order, qty, sector, grade, zone, turn))
        pending = keep
        # 3) mark to market
        mv = sum(lv.sim.remaining * lv.qty * (C[i, sym_idx[lv.sim.symbol]]
                 if not np.isnan(C[i, sym_idx[lv.sim.symbol]]) else lv.sim.entry) for lv in live)
        eq = cash + mv
        equity.append((d, eq, mv))
        # 4) new signals at the close of d
        zone = str(zones.iloc[i]) if use_gate and zones.iloc[i] is not None else "FULL"
        if not use_gate:
            zone = "FULL"
        mult = s.gate.multipliers.get(zone, 0.0)
        if mult <= 0:
            continue
        cands = _candidates(ss, i, zone, s, rng)
        if cands.empty:
            continue
        held = {lv.sim.symbol for lv in live} | {o.symbol for o, *_ in pending}
        open_risk = sum(max(0.0, (C[i, sym_idx[lv.sim.symbol]] - lv.sim.stop)) * lv.qty * lv.sim.remaining
                        for lv in live if not np.isnan(C[i, sym_idx[lv.sim.symbol]]))
        open_risk += sum((o.trigger - o.stop) * q for o, q, *_ in pending)
        sectors: dict[str, int] = {}
        for sec in [lv.sector for lv in live] + [p[2] for p in pending]:
            sectors[sec] = sectors.get(sec, 0) + 1
        state = PortfolioState(open_risk_inr=open_risk, sector_counts=sectors, open_symbols=held)
        plans = []
        for sym, r in cands.head(3 * s.gate.max_cards[zone]).iterrows():
            setup_name = SETUP_NAMES[int(r["setup"])]
            res = r["high52"] if r["high52"] > r["trigger"] else None
            p = plan_trade(sym, setup_name, float(r["trigger"]), float(r["stop"]), float(r["atr"]),
                           float(C[i, sym_idx[sym]]), int(r["validity"]), s.risk, s.costs,
                           limit_low=None if pd.isna(r["limit_low"]) else float(r["limit_low"]),
                           median_turnover=float(r["turnover"]) if pd.notna(r["turnover"]) else None,
                           grade=str(r["grade"]), sector=str(industry.get(sym, "Unknown")),
                           score=float(r["score"]), resistance=res)
            plans.append(p)
        acct = replace(s.account, capital_inr=eq)
        size_plans(plans, acct, s.costs, mult, state, s.gate.max_cards[zone], s.risk.min_net_rr_t1)
        for p in plans:
            if p.status != "SIZED":
                continue
            order = Order(p.symbol, d, p.setup, p.entry, p.stop, p.atr, p.validity_sessions, p.limit_low)
            pending.append((order, p.qty, p.sector, p.grade, zone, p.median_turnover))

    eq = pd.DataFrame(equity, columns=["date", "equity", "invested"]).set_index("date")
    tr = pd.DataFrame(trades)
    summary = {"label": label, "start": f"{eq.index[0]:%Y-%m-%d}" if len(eq) else None,
               "end": f"{eq.index[-1]:%Y-%m-%d}" if len(eq) else None,
               "cagr": round(cagr(eq["equity"]), 4) if len(eq) else 0.0,
               "max_drawdown": round(max_drawdown(eq["equity"]), 4) if len(eq) else 0.0,
               "exposure": round(float((eq["invested"] / eq["equity"]).mean()), 3) if len(eq) else 0.0,
               "open_positions_at_end": len(live)}
    summary.update(trade_stats(tr["net_r"]) if not tr.empty else trade_stats(pd.Series(dtype=float)))
    groups = {}
    if not tr.empty:
        tr["year"] = pd.to_datetime(tr["entry_date"]).dt.year
        for g in ("year", "zone", "setup", "grade", "exit_reason"):
            groups[g] = tr.groupby(g)["net_r"].apply(lambda x: pd.Series(trade_stats(x))).unstack()
    return BacktestResult(label, eq["equity"] if len(eq) else pd.Series(dtype=float), tr, summary, groups)


def random_benchmark(panel: Panel, ss: StockSignals, zones: pd.Series, s: Settings, seeds: int,
                     start: pd.Timestamp | None = None, use_gate: bool = True) -> pd.DataFrame:
    rows = []
    for seed in range(seeds):
        r = run_strategy_backtest(panel, ss, zones, s, start=start, use_gate=use_gate,
                                  random_seed=seed, label=f"random_{seed}")
        rows.append(r.summary)
    return pd.DataFrame(rows)


def oos_split(result: BacktestResult, months: int) -> dict[str, dict]:
    tr = result.trades
    if tr.empty:
        return {}
    cut = pd.to_datetime(tr["signal_date"]).max() - pd.DateOffset(months=months)
    ins = tr[pd.to_datetime(tr["signal_date"]) <= cut]["net_r"]
    oos = tr[pd.to_datetime(tr["signal_date"]) > cut]["net_r"]
    return {"in_sample": trade_stats(ins), "out_of_sample": trade_stats(oos), "cutoff": f"{cut:%Y-%m-%d}"}
