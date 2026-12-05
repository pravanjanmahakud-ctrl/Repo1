"""Daily orchestration: refresh -> gate -> scan -> analyse -> size -> journal -> outputs.

Every step degrades gracefully: a failing source is logged with status PARTIAL/STALE and the
run continues with whatever is trustworthy. Nothing is silently reused from an earlier day.
"""
from __future__ import annotations

import json
import logging
from dataclasses import asdict, dataclass, field
from datetime import date, timedelta
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from swing import DISCLAIMER
from swing.analyst.blender import blend
from swing.analyst.claude_client import ClaudeAnalyst
from swing.analyst.metrics import compute_metrics, metrics_hash
from swing.analyst.vetoes import evaluate_vetoes
from swing.backtest.trade_sim import Order, simulate_order
from swing.config import Settings
from swing.data.calendar import expected_latest_session, next_sessions, now_ist, today_ist
from swing.data.panel import Panel, load_panel
from swing.data.quality import validate_history
from swing.data.storage import Storage
from swing.risk.portfolio import drawdown_governor, portfolio_state
from swing.risk.sizing import size_plans
from swing.scanner.scanner import LiveInputs, ScanResult, run_scan
from swing.signals.regime import (GateResult, build_gate_result, compute_regime, load_events,
                                  market_series, upcoming_events)
from swing.signals.stock_factors import compute_stock_signals

log = logging.getLogger(__name__)


# =========================================================================== data refresh
def refresh_data(s: Settings, storage: Storage, as_of: date | None = None) -> dict[str, str]:
    """Fetch everything that is missing. Returns {source: status}."""
    from swing.data.http import FetchError
    from swing.data.nse_fetcher import NSEFetcher
    from swing.data.price_fetcher import reconcile_with_bhavcopy, update_prices

    status: dict[str, str] = {}
    nse = NSEFetcher(s.data)
    today = as_of or today_ist()

    def record(src: str, st: str, as_of_: str | None, msg: str = "") -> None:
        status[src] = st
        storage.log_run(src, st, as_of_, msg)
        (log.info if st == "OK" else log.warning)("%s: %s %s %s", src, st, as_of_ or "", msg)

    # universe (weekly)
    last_uni = storage.get_meta("universe_refreshed")
    if last_uni is None or (today - pd.Timestamp(last_uni).date()).days >= s.data.universe_refresh_days:
        try:
            uni = nse.nifty500(today.isoformat())
            storage.execute("DELETE FROM universe")
            storage.upsert_df("universe", uni)
            storage.set_meta("universe_refreshed", today.isoformat())
            record("universe", "OK", today.isoformat(), f"{len(uni)} symbols")
        except Exception as exc:  # noqa: BLE001
            n = storage.scalar("SELECT COUNT(*) FROM universe")
            record("universe", "STALE" if n else "FAILED", last_uni, f"using cached list ({n}): {exc}")
    universe = list(storage.load_table("universe")["symbol"])
    if not universe:
        raise RuntimeError("No Nifty 500 list available (network and cache both empty).")

    try:
        hol = nse.holidays()
        storage.upsert_df("holidays", hol)
        record("holidays", "OK", today.isoformat())
    except Exception as exc:  # noqa: BLE001
        record("holidays", "STALE", None, str(exc))
    holidays = list(storage.load_table("holidays")["date"])
    target = expected_latest_session(now_ist(), holidays) if as_of is None else as_of

    # bhavcopy + delivery: backfill missing sessions only
    have = set(storage.query("SELECT DISTINCT date FROM bhavcopy")["date"])
    start = target - timedelta(days=int(s.data.delivery_backfill_days * 1.45))
    d, fetched, failed = start, 0, []
    hol_set = {pd.Timestamp(h).date() for h in holidays}
    latest_bhav = None
    while d <= target:
        if d.weekday() < 5 and d not in hol_set and d.isoformat() not in have:
            try:
                bhav, deliv, src = nse.bhav_and_delivery(d)
                storage.upsert_df("bhavcopy", bhav)
                storage.upsert_df("delivery", deliv)
                fetched += 1
                latest_bhav = d.isoformat()
            except FetchError as exc:
                if "404" not in str(exc):
                    failed.append(d.isoformat())
            except Exception as exc:  # noqa: BLE001
                failed.append(f"{d}: {exc}")
        d += timedelta(days=1)
    last_b = storage.scalar("SELECT MAX(date) FROM bhavcopy")
    st = "OK" if last_b == target.isoformat() else ("PARTIAL" if last_b else "FAILED")
    record("bhavcopy_delivery", st, last_b, f"fetched {fetched}, failed {len(failed)}")

    errors = update_prices(storage, universe, s.data, target)
    last_p = storage.scalar("SELECT MAX(date) FROM ohlcv WHERE symbol = 'NIFTY50'") or \
        storage.scalar("SELECT MAX(date) FROM ohlcv")
    record("prices", "OK" if not errors else "PARTIAL", last_p, f"{len(errors)} symbols failed")
    if last_b:
        fixed = reconcile_with_bhavcopy(storage, last_b, s.data.close_mismatch_pct)
        if fixed:
            storage.log_run("reconcile", "OK", last_b, f"{len(fixed)} bars replaced with NSE close")

    for name, fn in (("fii_dii", lambda: storage.upsert_df("fii_dii", nse.fii_dii())),
                     ("surveillance", lambda: storage.upsert_df("surveillance", nse.surveillance(target.isoformat()))),
                     ("price_bands", lambda: storage.upsert_df("price_bands", nse.price_bands(target.isoformat())))):
        try:
            fn()
            record(name, "OK", target.isoformat())
        except Exception as exc:  # noqa: BLE001
            record(name, "STALE", None, str(exc))
    try:
        storage.upsert_df("corp_actions", nse.corp_actions(target - timedelta(days=10), target + timedelta(days=45)))
        storage.upsert_df("events", nse.board_meetings(target - timedelta(days=45), target + timedelta(days=45)))
        record("corporate_calendar", "OK", target.isoformat())
    except Exception as exc:  # noqa: BLE001
        record("corporate_calendar", "STALE", None, str(exc))
    try:
        pcr = nse.nifty_pcr()
        storage.set_meta("pcr", {"value": pcr, "date": target.isoformat()})
        record("option_chain_pcr", "OK" if pcr else "UNAVAILABLE", target.isoformat())
    except Exception as exc:  # noqa: BLE001
        record("option_chain_pcr", "UNAVAILABLE", None, str(exc))
    return status


def seed_demo(s: Settings, storage: Storage) -> None:
    """Load synthetic data into the DEMO database (never the real one)."""
    from swing.demo import generate_market

    assert s.demo, "seed_demo must only run with demo settings"
    m = generate_market()
    storage.execute("DELETE FROM universe")
    storage.upsert_df("universe", m["universe"])
    storage.upsert_df("ohlcv", m["ohlcv"])
    storage.upsert_df("delivery", m["delivery"])
    bh = m["bhav"].copy()
    for c in ("open", "high", "low", "close", "prev_close", "volume"):
        bh[c] = np.nan
    storage.upsert_df("bhavcopy", bh[["symbol", "series", "date", "open", "high", "low", "close",
                                      "prev_close", "volume", "turnover_inr"]])
    storage.upsert_df("fii_dii", m["fii"])
    last = m["ohlcv"]["date"].max()
    for src in ("universe", "prices", "bhavcopy_delivery", "fii_dii"):
        storage.log_run(src, "DEMO", last, "synthetic data")


# =========================================================================== daily report
@dataclass
class DailyReport:
    generated_at: str
    as_of: str
    demo: bool
    gate: dict[str, Any]
    scan: dict[str, Any]
    plans: list[dict[str, Any]]
    analysis: list[dict[str, Any]]
    vetoed: list[dict[str, Any]]
    watchlists: dict[str, list[dict[str, Any]]]
    portfolio: dict[str, Any]
    data_quality: dict[str, Any]
    ai_cost: dict[str, Any]
    warnings: list[str] = field(default_factory=list)
    disclaimer: str = DISCLAIMER

    def to_json(self) -> str:
        return json.dumps(asdict(self), default=_json_default, indent=1)


def _json_default(o: Any) -> Any:
    if isinstance(o, (np.integer,)):
        return int(o)
    if isinstance(o, (np.floating,)):
        return None if np.isnan(o) else float(o)
    if isinstance(o, (pd.Timestamp, date)):
        return o.isoformat()
    if isinstance(o, set):
        return sorted(o)
    return str(o)


def _records(df: pd.DataFrame) -> list[dict[str, Any]]:
    if df is None or df.empty:
        return []
    return json.loads(df.replace({np.nan: None}).to_json(orient="records", default_handler=str))


def _live_inputs(storage: Storage, as_of: str) -> LiveInputs:
    li = LiveInputs()
    ser = storage.query("SELECT symbol, series FROM bhavcopy WHERE date = (SELECT MAX(date) FROM bhavcopy) "
                        "AND series IS NOT NULL AND close IS NOT NULL")
    if not ser.empty:
        # A symbol listed in EQ wins; otherwise its (BE/BZ...) series.
        ser = ser.sort_values("series", key=lambda x: x != "EQ").drop_duplicates("symbol")
        li.series = ser.set_index("symbol")["series"]
    surv_date = storage.scalar("SELECT MAX(date) FROM surveillance")
    if surv_date:
        li.surveillance = storage.query("SELECT symbol, list_name FROM surveillance WHERE date = ?", (surv_date,))
        if surv_date < as_of:
            li.missing.append(f"surveillance lists from {surv_date}")
    band_date = storage.scalar("SELECT MAX(date) FROM price_bands")
    if band_date:
        b = storage.query("SELECT symbol, band FROM price_bands WHERE date = ? AND series = 'EQ'", (band_date,))
        li.bands = b.set_index("symbol")["band"]
    ev = storage.load_table("events")
    li.board_meetings = ev if not ev.empty else None
    ca = storage.load_table("corp_actions")
    li.corp_actions = ca if not ca.empty else None
    li.holidays = list(storage.load_table("holidays")["date"])
    return li


def _bands_series(li: LiveInputs) -> pd.Series | None:
    if li.bands is None or li.bands.empty:
        return None
    return pd.to_numeric(li.bands.replace({"No Band": np.nan}), errors="coerce")


def run_daily(s: Settings, storage: Storage, skip_ai: bool = False, claude_client: Any = None,
              fetch_announcements: bool = True) -> DailyReport:
    warnings: list[str] = []
    start = (today_ist() - timedelta(days=int(365.25 * s.data.history_years) + 10)).isoformat()
    panel = load_panel(storage, s.data, start if not s.demo else None)

    # data quality: drop broken symbols
    qres = validate_history(panel.close, s.data.validation_window, s.data.max_missing_bar_pct)
    bad = {q.symbol: q.reason for q in qres if not q.ok}
    if bad:
        keep = [c for c in panel.symbols if c not in bad]
        panel = _subset(panel, keep)
        warnings.append(f"{len(bad)} symbols dropped by data-quality checks (see data_quality)")
    as_of = f"{panel.dates[-1]:%Y-%m-%d}"
    li = _live_inputs(storage, as_of)

    # ---------------------------------------------------------------- Layer 1
    rf = compute_regime(panel, s.gate)
    events = load_events(s.paths.events_file)
    ev_window = next_sessions(panel.dates[-1].date(), s.gate.event_lookahead_sessions, li.holidays)
    ev_hits = upcoming_events(events, ev_window)
    positions = storage.load_table("positions")
    gov = drawdown_governor(positions, s.account, s.gate)
    pcr_meta = storage.get_meta("pcr") or {}
    pcr = pcr_meta.get("value") if pcr_meta.get("date") == as_of else None
    fresh = storage.freshness()
    data_as_of = {r["source"]: f"{r['data_as_of']} ({r['status']})" for _, r in fresh.iterrows()}
    gate = build_gate_result(rf, s.gate, pcr=pcr, events=ev_hits, governor=gov, data_as_of=data_as_of)
    storage.upsert_df("gate_history", pd.DataFrame({
        "date": rf.scores.index.strftime("%Y-%m-%d"), "composite": rf.composite.to_numpy(),
        "smoothed": rf.smoothed.to_numpy(), "zone": rf.zone.to_numpy(),
        "multiplier": rf.zone.map(s.gate.multipliers).to_numpy(), "payload": None}))
    storage.execute("UPDATE gate_history SET payload = ? WHERE date = ?",
                    (json.dumps(gate.to_dict(), default=_json_default), as_of))

    # ---------------------------------------------------------------- Layer 2
    ss = compute_stock_signals(panel, s.scanner, s.setups, bands=_bands_series(li))
    state = portfolio_state(positions, panel.close.iloc[-1])
    scan = run_scan(panel, ss, gate.zone, s, li, state.open_symbols)
    warnings.extend(scan.warnings)
    if not positions.empty or storage.get_meta("positions_tracked"):
        pass
    else:
        warnings.append("No positions recorded: open risk and sector exposure assumed zero")

    # ---------------------------------------------------------------- Layer 3
    analysis_rows, vetoed_out = [], []
    analyst = ClaudeAnalyst(s.claude, storage, claude_client)
    planned = [p for p in scan.plans if p.status != "SKIPPED"][: s.scanner.top_n_for_analysis]
    if planned and not skip_ai:
        from swing.data.fundamentals_fetcher import FundamentalsFetcher
        ff = None if s.demo else FundamentalsFetcher(s.data, storage)
        nse = None
        if fetch_announcements and not s.demo:
            from swing.data.nse_fetcher import NSEFetcher
            nse = NSEFetcher(s.data)
        rows = []
        for p in planned:
            last_res = _last_results_date(li, p.symbol, as_of)
            payload, src = (None, "demo: fundamentals not simulated") if ff is None else ff.get(p.symbol, last_res)
            is_fin = p.sector in s.data.financial_industries
            m = compute_metrics(payload, is_fin)
            m["fundamentals_source"] = src
            m["last_results_date"] = last_res
            ann: list[str] = []
            if nse is not None:
                try:
                    d1 = panel.dates[-1].date()
                    ann = nse.announcements(p.symbol, d1 - timedelta(days=30), d1)
                except Exception as exc:  # noqa: BLE001
                    log.info("Announcements %s unavailable: %s", p.symbol, exc)
            findings = evaluate_vetoes(m, s.vetoes, p.sector, ann)
            tech = {"setup": p.setup, "l2_score": p.score, "tags": p.tags, "close": p.close}
            rr = analyst.review(p.symbol, p.sector, m, metrics_hash(m), ann, tech) if m.get("available") else None
            rows.append((p.symbol, p.score, findings, rr))
            analysis_rows.append({"symbol": p.symbol, "metrics": m, "announcements": ann})
        blended = {b.symbol: b for b in blend(rows)}
        for p in planned:
            b = blended[p.symbol]
            p.score = b.final_score
            if b.vetoed:
                p.status = "SKIPPED"
                p.skip_reason = "VETO: " + "; ".join(f.message for f in b.findings if f.severity == "VETO")
                vetoed_out.append({"symbol": p.symbol, "reasons": [f.message for f in b.findings if f.severity == "VETO"]})
            for f in b.findings:
                if f.severity in ("WARN", "INFO"):
                    p.warnings.append(f.message)
            if b.ai_disqualifiers and not b.vetoed:
                p.grade = "B"
                p.warnings.append("AI flagged: " + "; ".join(f"{d['issue']} ({d['metric']})" for d in b.ai_disqualifiers))
        for a in analysis_rows:
            b = blended[a["symbol"]]
            a.update({"l2_score": b.l2_score, "final_score": b.final_score, "quality": b.quality,
                      "ai_status": b.ai_status, "vetoed": b.vetoed, "l2_rank": b.l2_rank,
                      "final_rank": b.final_rank, "rank_delta": b.rank_delta, "rationale": b.rationale,
                      "findings": [f.to_dict() for f in b.findings], "review": b.review_json,
                      "ai_disqualifiers": b.ai_disqualifiers})
        order = {b.symbol: i for i, b in enumerate(blend(rows))}
        scan.plans.sort(key=lambda p: (p.status == "SKIPPED", order.get(p.symbol, 10_000), -p.score))
    elif skip_ai:
        warnings.append("Layer 3 skipped (--skip-ai): no fundamental screen applied")

    # ---------------------------------------------------------------- sizing
    size_plans(scan.plans, s.account, s.costs, gate.multiplier, state, s.gate.max_cards[gate.zone],
               s.risk.min_net_rr_t1)
    if not state.positions_known:
        warnings.append("Open risk unknown - assuming 0")

    # ---------------------------------------------------------------- journal
    _write_journal(storage, scan, gate, as_of)
    update_journal(storage, panel, ss, s)

    report = DailyReport(
        generated_at=now_ist().isoformat(timespec="seconds"), as_of=as_of, demo=s.demo,
        gate=gate.to_dict(),
        scan={"universe": scan.universe_size, "passed": scan.passed_count, "zone": scan.zone,
              "candidates": _records(scan.candidates), "warnings": scan.warnings,
              "delivery_available": ss.delivery_available},
        plans=[p.to_dict() for p in scan.plans], analysis=analysis_rows, vetoed=vetoed_out,
        watchlists={"no_setup": _records(scan.watch_no_setup), "extended": _records(scan.watch_extended),
                    "rs_leaders": _records(scan.rs_leaders)},
        portfolio={"open_risk_inr": round(state.open_risk_inr, 2), "sectors": state.sector_counts,
                   "open_symbols": sorted(state.open_symbols), "governor": gov,
                   "risk_budget_inr": s.account.max_open_risk_pct * s.account.capital_inr},
        data_quality={"dropped": bad, "rejected": _records(scan.rejected),
                      "turnover_estimated": panel.turnover_is_estimate, "freshness": _records(fresh)},
        ai_cost={"input_tokens": analyst.run_input_tokens, "output_tokens": analyst.run_output_tokens,
                 "usd": round(analyst.run_cost_usd, 4), "model": s.claude.model},
        warnings=warnings)
    save_report(s, report, scan)
    return report


def _last_results_date(li: LiveInputs, sym: str, as_of: str) -> str | None:
    bm = li.board_meetings
    if bm is None or bm.empty:
        return None
    mine = bm[(bm["symbol"] == sym) & (bm["date"] <= as_of)]
    mine = mine[mine["purpose"].str.contains("result", case=False, na=False)]
    return None if mine.empty else str(mine["date"].max())


def _subset(panel: Panel, keep: list[str]) -> Panel:
    def k(df: pd.DataFrame) -> pd.DataFrame:
        return df[keep]
    return Panel(open=k(panel.open), high=k(panel.high), low=k(panel.low), close=k(panel.close),
                 volume=k(panel.volume), volume_avg=k(panel.volume_avg), turnover=k(panel.turnover),
                 deliv_qty=k(panel.deliv_qty), deliv_pct=k(panel.deliv_pct), indices=panel.indices,
                 fii=panel.fii, industry=panel.industry.reindex(keep), series=panel.series.reindex(keep),
                 turnover_is_estimate=panel.turnover_is_estimate)


def _write_journal(storage: Storage, scan: ScanResult, gate: GateResult, as_of: str) -> None:
    rows = []
    for p in scan.plans:
        rows.append({"run_date": as_of, "symbol": p.symbol, "status": p.status, "reason": p.skip_reason,
                     "score": p.score, "final_score": p.score, "setup": p.setup, "grade": p.grade,
                     "trigger": p.entry, "limit_high": p.entry if p.setup == "BREAKOUT_FRESH" else None,
                     "stop": p.stop, "validity": p.validity_sessions, "zone": gate.zone, "sector": p.sector,
                     "close": p.close, "atr": p.atr})
    if rows:
        storage.execute("DELETE FROM signal_journal WHERE run_date = ?", (as_of,))
        storage.upsert_df("signal_journal", pd.DataFrame(rows))


def update_journal(storage: Storage, panel: Panel, ss: Any, s: Settings) -> int:
    """Evaluate journal entries with the exact trade-card rules (in R) and forward returns."""
    j = storage.query("SELECT * FROM signal_journal WHERE evaluated_at IS NULL OR exit_reason IN "
                      "('PENDING', 'OPEN') OR ret20 IS NULL")
    if j.empty:
        return 0
    mkt, _ = market_series(panel)
    updated = []
    for _, r in j.iterrows():
        sym = r["symbol"]
        if sym not in panel.symbols:
            continue
        rd = pd.Timestamp(r["run_date"])
        after = panel.dates[panel.dates > rd]
        if len(after) == 0:
            continue
        bars = pd.DataFrame({"open": panel.open[sym], "high": panel.high[sym], "low": panel.low[sym],
                             "close": panel.close[sym], "ema10": ss.ema10[sym], "ema20": ss.ema20[sym]}).loc[after]
        order = Order(sym, rd, r["setup"], float(r["trigger"]), float(r["stop"]), float(r["atr"] or 0),
                      int(r["validity"] or 0))
        from swing.risk.costs import cost_per_share_estimate
        res = simulate_order(order, bars, s.risk, cost_per_share_estimate(float(r["trigger"]), s.costs))
        c0 = panel.close[sym].get(rd)
        m0 = mkt.get(rd)
        rec = {"run_date": r["run_date"], "symbol": sym, **{k: r[k] for k in j.columns
                                                          if k not in ("triggered", "fill_date", "fill_price",
                                                                       "outcome_r", "exit_reason", "evaluated_at",
                                                                       "ret5", "ret10", "ret20", "bench5",
                                                                       "bench10", "bench20", "run_date", "symbol")}}
        rec.update({"triggered": res.get("triggered"), "fill_date": res.get("fill_date"),
                    "fill_price": res.get("fill_price"), "outcome_r": res.get("outcome_r"),
                    "exit_reason": res.get("exit_reason"), "evaluated_at": now_ist().isoformat(timespec="seconds")})
        for n in (5, 10, 20):
            if len(after) >= n and pd.notna(c0):
                rec[f"ret{n}"] = float(panel.close[sym].loc[after[n - 1]] / c0 - 1)
                rec[f"bench{n}"] = float(mkt.loc[after[n - 1]] / m0 - 1) if pd.notna(m0) else None
            else:
                rec[f"ret{n}"] = None
                rec[f"bench{n}"] = None
        updated.append(rec)
    if updated:
        storage.upsert_df("signal_journal", pd.DataFrame(updated))
    return len(updated)


def save_report(s: Settings, report: DailyReport, scan: ScanResult | None = None) -> Path:
    out_dir = s.paths.outputs / ("demo" if s.demo else "live") / report.as_of
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "report.json").write_text(report.to_json(), encoding="utf-8")
    disclaimer = f"# {DISCLAIMER}\n"
    if report.plans:
        df = pd.DataFrame(report.plans)
        with open(out_dir / "trade_plans.csv", "w", encoding="utf-8", newline="") as fh:
            fh.write(disclaimer)
            df.to_csv(fh, index=False)
    if scan is not None and not scan.candidates.empty:
        with open(out_dir / "candidates.csv", "w", encoding="utf-8", newline="") as fh:
            fh.write(disclaimer)
            scan.candidates.to_csv(fh, index=False)
    latest = s.paths.outputs / ("demo" if s.demo else "live") / "latest.json"
    latest.write_text(json.dumps({"as_of": report.as_of, "path": str(out_dir / "report.json")}), encoding="utf-8")
    return out_dir


def load_latest_report(s: Settings) -> dict[str, Any] | None:
    latest = s.paths.outputs / ("demo" if s.demo else "live") / "latest.json"
    if not latest.exists():
        return None
    try:
        path = Path(json.loads(latest.read_text(encoding="utf-8"))["path"])
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, KeyError, ValueError):
        return None
