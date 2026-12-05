"""Streamlit dashboard: `streamlit run app.py`.

Reads the latest daily report (outputs/<mode>/latest.json), the SQLite cache and backtest.json.
Nothing on these pages is computed from data newer than the report's as-of date.
"""
from __future__ import annotations

import json
import subprocess
import sys
from dataclasses import replace
from datetime import date
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from swing import DISCLAIMER
from swing.config import PROJECT_ROOT, load_settings
from swing.data.storage import Storage

BG, PANEL, GRID = "#0b0e17", "#131826", "#232a3b"
TEXT, MUTED = "#efefef", "#9c9c9c"
BLUE, ORANGE = "#338ced", "#e76624"
ZONE_COLORS = {"FULL": "#0aac23", "REDUCED": "#fbb315", "DEFENSIVE": "#dc3c3d"}
ZONE_TEXT = {"FULL": "FULL DEPLOY", "REDUCED": "REDUCED", "DEFENSIVE": "DEFENSIVE"}

st.set_page_config(page_title="NSE Swing Selector", layout="wide", page_icon=None)
st.markdown(f"""
<style>
.stApp {{ background-color: {BG}; }}
.tile {{ background:{PANEL}; border:1px solid {GRID}; border-radius:10px; padding:12px 14px; height:100%; }}
.tile.na {{ opacity:0.45; }}
.tile .lbl {{ color:{MUTED}; font-size:0.78rem; text-transform:uppercase; letter-spacing:.04em; }}
.tile .val {{ color:{TEXT}; font-size:1.7rem; font-weight:600; }}
.tile .sub {{ color:{MUTED}; font-size:0.78rem; }}
.bar {{ height:6px; background:{GRID}; border-radius:3px; margin-top:6px; }}
.bar > div {{ height:6px; border-radius:3px; background:{BLUE}; }}
.zone {{ display:inline-block; padding:6px 14px; border-radius:8px; font-weight:700; color:#0b0e17; }}
.card {{ background:{PANEL}; border:1px solid {GRID}; border-radius:12px; padding:14px 16px; margin-bottom:12px; }}
.up {{ color:#0aac23; text-shadow:0 0 8px rgba(10,172,35,.7); font-weight:700; }}
.down {{ color:#dc3c3d; text-shadow:0 0 8px rgba(220,60,61,.7); font-weight:700; }}
.demo {{ background:#fbb315; color:#0b0e17; padding:8px 12px; border-radius:8px; font-weight:700; margin-bottom:10px; }}
.badge {{ display:inline-block; padding:2px 8px; border-radius:6px; font-size:0.75rem; margin-right:4px;
          border:1px solid {GRID}; color:{TEXT}; }}
.footer {{ color:{MUTED}; font-size:0.75rem; border-top:1px solid {GRID}; margin-top:24px; padding-top:8px; }}
</style>""", unsafe_allow_html=True)


# ============================================================================ data access
def _mtime(p: Path) -> float:
    return p.stat().st_mtime if p.exists() else 0.0


@st.cache_data(show_spinner=False)
def load_json(path: str, _mtime_key: float) -> Any:
    p = Path(path)
    if not p.exists():
        return None
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except ValueError:
        return None


def latest_report(mode: str) -> dict | None:
    latest = PROJECT_ROOT / "outputs" / mode / "latest.json"
    meta = load_json(str(latest), _mtime(latest))
    if not meta:
        return None
    p = Path(meta["path"])
    return load_json(str(p), _mtime(p))


@st.cache_data(show_spinner=False)
def query(db: str, sql: str, _key: float, params: tuple = ()) -> pd.DataFrame:
    if not Path(db).exists():
        return pd.DataFrame()
    return Storage(db).query(sql, params)


def plot_layout(fig: go.Figure, height: int = 320, title: str | None = None) -> go.Figure:
    fig.update_layout(height=height, paper_bgcolor=BG, plot_bgcolor=BG, font=dict(color=TEXT),
                      margin=dict(l=40, r=20, t=40 if title else 10, b=30), title=title,
                      hovermode="x unified", legend=dict(orientation="h", y=1.08, x=0))
    fig.update_xaxes(gridcolor=GRID, zeroline=False, showline=False)
    fig.update_yaxes(gridcolor=GRID, zeroline=False, showline=False)
    return fig


def zone_badge(zone: str) -> str:
    return f'<span class="zone" style="background:{ZONE_COLORS.get(zone, MUTED)}">{ZONE_TEXT.get(zone, zone)}</span>'


def fmt(x: Any, nd: int = 1, suffix: str = "") -> str:
    if x is None or (isinstance(x, float) and np.isnan(x)):
        return "n/a"
    return f"{x:,.{nd}f}{suffix}"


# ============================================================================ sidebar
st.sidebar.title("NSE Swing Selector")
mode = "demo" if st.sidebar.toggle("Demo mode (synthetic data)", value=False) else "live"
settings = load_settings(demo=mode == "demo")
db_path = str(settings.db_path)
db_key = _mtime(Path(db_path))
report = latest_report(mode)

st.sidebar.subheader("Data freshness")
fresh = query(db_path, """SELECT r.source, r.status, r.data_as_of FROM run_log r JOIN
    (SELECT source, MAX(run_at) m FROM run_log GROUP BY source) x ON r.source = x.source AND r.run_at = x.m
    ORDER BY r.source""", db_key)
if fresh.empty:
    st.sidebar.caption("No runs recorded yet.")
else:
    for _, r in fresh.iterrows():
        icon = {"OK": "OK", "DEMO": "DEMO", "PARTIAL": "PARTIAL", "STALE": "STALE"}.get(r["status"], r["status"])
        st.sidebar.markdown(f"<span class='badge'>{icon}</span> **{r['source']}** · {r['data_as_of'] or 'n/a'}",
                            unsafe_allow_html=True)

st.sidebar.subheader("Capital & risk")
cap = st.sidebar.number_input("Account capital (Rs)", value=float(settings.account.capital_inr), step=50_000.0)
risk = st.sidebar.number_input("Risk per trade (%)", value=settings.account.risk_per_trade_pct * 100, step=0.25,
                               min_value=0.1, max_value=3.0) / 100
max_open = st.sidebar.number_input("Max open risk (%)", value=settings.account.max_open_risk_pct * 100, step=0.5,
                                   min_value=1.0, max_value=15.0) / 100

c1, c2 = st.sidebar.columns(2)
if c1.button("Refresh + run", help="Fetch NSE/yfinance data, then run all layers (takes minutes)",
             disabled=mode == "demo"):
    with st.spinner("Refreshing data and running all layers..."):
        out = subprocess.run([sys.executable, "run_daily.py"], cwd=PROJECT_ROOT, capture_output=True, text=True)
    st.sidebar.code((out.stdout or "")[-1500:] + (out.stderr or "")[-800:])
    st.cache_data.clear()
if c2.button("Recompute", help="Re-run all layers on cached data with the capital & risk inputs above"):
    from swing.pipeline import run_daily, seed_demo
    s2 = settings.with_account(capital_inr=cap, risk_per_trade_pct=risk, max_open_risk_pct=max_open)
    stg = Storage(s2.db_path)
    if s2.demo and not stg.scalar("SELECT COUNT(*) FROM ohlcv"):
        seed_demo(s2, stg)
    with st.spinner("Running..."):
        try:
            run_daily(s2, stg, skip_ai=not bool(s2.claude.api_key))
        except Exception as exc:  # noqa: BLE001
            st.sidebar.error(f"Run failed: {exc}")
    st.cache_data.clear()
    st.rerun()

page = st.sidebar.radio("Page", ["1 · Market Gate", "2 · Scanner", "3 · Trade Plans", "4 · Positions & Risk",
                                 "5 · Performance"])
st.sidebar.caption(DISCLAIMER)

if mode == "demo":
    st.markdown("<div class='demo'>DEMO MODE: every number on this page comes from SYNTHETIC data generated for "
                "testing. Do not trade from it.</div>", unsafe_allow_html=True)
if report is None:
    st.info("No report yet. Live: run `python run_daily.py` after 20:00 IST. Demo: toggle demo mode and press "
            "Recompute.")
    st.markdown(f"<div class='footer'>{DISCLAIMER}</div>", unsafe_allow_html=True)
    st.stop()

gate = report["gate"]
zone = gate["zone"]


def gate_banner() -> None:
    st.markdown(f"{zone_badge(zone)} &nbsp; score **{fmt(gate['smoothed'])}** · size multiplier "
                f"**{gate['multiplier']:.1f}x** · as of **{report['as_of']}**", unsafe_allow_html=True)


def preservation_message() -> None:
    st.error("CAPITAL PRESERVATION: the market gate is DEFENSIVE. No new entries. Tighten stops on open "
             "positions to the 10-EMA or the most recent swing low. Use the watch-only list below to prepare "
             "for the next uptrend.")
    lead = pd.DataFrame(report["watchlists"]["rs_leaders"])
    if not lead.empty:
        st.subheader("Relative-strength leaders (watch only, no trades)")
        st.dataframe(lead, hide_index=True, width="stretch")


# ============================================================================ page 1
if page.startswith("1"):
    st.title("Market Gate")
    l, r = st.columns([1, 2])
    with l:
        st.markdown(f"<div class='tile'><div class='lbl'>Composite (3-day smoothed)</div>"
                    f"<div class='val' style='font-size:3rem'>{fmt(gate['smoothed'])}</div>"
                    f"{zone_badge(zone)}<div class='sub' style='margin-top:8px'>Raw today {fmt(gate['composite'])} · "
                    f"base {gate['base_multiplier']}x → applied {gate['multiplier']}x</div></div>",
                    unsafe_allow_html=True)
    with r:
        st.markdown("**Supporting**")
        for c in gate["contributors_positive"]:
            st.markdown(f"- {c}")
        st.markdown("**Weighing**")
        for c in gate["contributors_negative"]:
            st.markdown(f"- {c}")
        for f in gate["flags"]:
            st.warning(f)
        for e in gate["events"]:
            st.warning(f"Event: {e}")
        gov = gate.get("governor") or {}
        if gov.get("state") and gov["state"] != "NORMAL":
            st.error(f"Drawdown governor: {gov['state']} (drawdown {gov['drawdown']:.1%}, "
                     f"losing streak {gov['losing_streak']})")

    names = ["index_trend", "breadth", "breakout_follow_through", "volatility", "risk_appetite", "flows_fx", "pcr"]
    cols = st.columns(len(names))
    for c, n in zip(cols, names):
        sig = gate["signals"][n]
        sc = sig["score"]
        na = sc is None
        width = 0 if na else sc
        sub = f"weight {sig['weight']:.2f} · {sig['status']}"
        c.markdown(f"<div class='tile{' na' if na else ''}' title='{sig['description']}'>"
                   f"<div class='lbl'>{n.replace('_', ' ')}</div><div class='val'>{fmt(sc, 0)}</div>"
                   f"<div class='bar'><div style='width:{width}%'></div></div>"
                   f"<div class='sub'>{sub}</div></div>", unsafe_allow_html=True)

    hist = query(db_path, "SELECT date, smoothed, zone FROM gate_history ORDER BY date", db_key)
    mkt = query(db_path, "SELECT date, close FROM ohlcv WHERE symbol = 'NIFTY500' ORDER BY date", db_key)
    if not hist.empty and not mkt.empty:
        df = mkt.merge(hist, on="date", how="inner")
        df["date"] = pd.to_datetime(df["date"])
        df = df[df["date"] >= df["date"].max() - pd.DateOffset(years=2)]
        fig = go.Figure()
        fig.add_trace(go.Scatter(x=df["date"], y=df["close"], name="Nifty 500", line=dict(color=TEXT, width=2)))
        runs = (df["zone"] != df["zone"].shift()).cumsum()
        seen = set()
        for _, g in df.groupby(runs):
            z = g["zone"].iloc[0]
            if z is None:
                continue
            fig.add_vrect(x0=g["date"].iloc[0], x1=g["date"].iloc[-1] + pd.Timedelta(days=1),
                          fillcolor=ZONE_COLORS.get(z, MUTED), opacity=0.13, line_width=0)
            if z not in seen:
                seen.add(z)
                fig.add_trace(go.Scatter(x=[None], y=[None], mode="markers", name=ZONE_TEXT[z],
                                         marker=dict(size=10, color=ZONE_COLORS[z], symbol="square")))
        st.plotly_chart(plot_layout(fig, 360, "Nifty 500, shaded by gate zone"), width="stretch")

    st.subheader("Gate backtest (proxy composite)")
    btp = PROJECT_ROOT / "outputs" / mode / "backtest.json"
    bt = load_json(str(btp), _mtime(btp))
    if bt is None:
        st.caption("Run `python run_backtest.py" + (" --demo" if mode == "demo" else "") + "` to populate.")
    else:
        g = bt["gate"]
        st.dataframe(pd.DataFrame(g["per_zone"]), hide_index=True, width="stretch")
        s = g["summary"]
        st.markdown(f"Gated on **{g['instrument']}**: CAGR {s['strategy_cagr']:.1%}, max DD {s['strategy_max_dd']:.1%} "
                    f"vs buy-and-hold CAGR {s['buyhold_cagr']:.1%}, max DD {s['buyhold_max_dd']:.1%} "
                    f"({s['start']} → {s['end']}, {s['zone_changes']} zone changes).")
        with st.expander("Sensitivity table"):
            st.dataframe(pd.DataFrame(g["sensitivity"]), hide_index=True, width="stretch")
        for w in g["warnings"]:
            st.warning(w)

# ============================================================================ page 2
elif page.startswith("2"):
    st.title("Scanner")
    gate_banner()
    for w in report["scan"]["warnings"]:
        st.warning(w)
    if zone == "DEFENSIVE":
        preservation_message()
    else:
        cand = pd.DataFrame(report["scan"]["candidates"])
        st.caption(f"{report['scan']['passed']} of {report['scan']['universe']} passed hard filters · "
                   f"{len(cand)} with a valid setup today")
        if not cand.empty:
            cand["tags"] = cand["tags"].apply(lambda t: ", ".join(t) if isinstance(t, list) else "")
            f1, f2, f3 = st.columns(3)
            secs = f1.multiselect("Sector", sorted(cand["sector"].unique()))
            setups = f2.multiselect("Setup", sorted(cand["setup"].unique()))
            min_score = f3.slider("Min L2 score", 0, 100, 0)
            v = cand[(cand["score"] >= min_score)]
            if secs:
                v = v[v["sector"].isin(secs)]
            if setups:
                v = v[v["setup"].isin(setups)]
            st.dataframe(v.round(2), hide_index=True, width="stretch", column_config={
                "score": st.column_config.ProgressColumn("L2 score", min_value=0, max_value=100, format="%.0f"),
                "turnover_cr": st.column_config.NumberColumn("ADTV Rs Cr", format="%.0f"),
                "deliv_pct5": st.column_config.NumberColumn("Deliv % 5D", format="%.0f"),
                "dist_to_52wh": st.column_config.NumberColumn("vs 52WH", format="percent")})
            csv = f"# {DISCLAIMER}\n" + v.to_csv(index=False)
            st.download_button("Download CSV", csv, file_name=f"candidates_{report['as_of']}.csv")

            sym = st.selectbox("Relative strength vs Nifty 500 (last 20 sessions)", list(v["symbol"]) or [None])
            if sym:
                px_ = query(db_path, "SELECT symbol, date, close FROM ohlcv WHERE symbol IN (?, 'NIFTY500') "
                                     "AND date <= ? ORDER BY date", db_key, (sym, report["as_of"]))
                w = px_.pivot(index="date", columns="symbol", values="close").dropna().tail(21)
                if len(w) > 2:
                    w = w / w.iloc[0] * 100
                    fig = go.Figure()
                    fig.add_trace(go.Scatter(x=w.index, y=w[sym], name=sym, line=dict(color=BLUE, width=2)))
                    fig.add_trace(go.Scatter(x=w.index, y=w["NIFTY500"], name="Nifty 500",
                                             line=dict(color=ORANGE, width=2)))
                    fig.update_yaxes(title="Indexed (start = 100)")
                    st.plotly_chart(plot_layout(fig, 300), width="stretch")

    t1, t2 = st.tabs(["Watchlist: no setup yet", "Watchlist: extended (wait for pullback)"])
    t1.dataframe(pd.DataFrame(report["watchlists"]["no_setup"]), hide_index=True, width="stretch")
    t2.dataframe(pd.DataFrame(report["watchlists"]["extended"]), hide_index=True, width="stretch")
    with st.expander("Rejected by filters (with reasons)"):
        st.dataframe(pd.DataFrame(report["data_quality"]["rejected"]), hide_index=True, width="stretch")
        if report["data_quality"]["dropped"]:
            st.write("Dropped by data-quality checks:", report["data_quality"]["dropped"])

# ============================================================================ page 3
elif page.startswith("3"):
    st.title("AI Analyst & Trade Plans")
    gate_banner()
    if zone == "DEFENSIVE":
        preservation_message()
    else:
        ana = pd.DataFrame(report["analysis"])
        if not ana.empty:
            st.subheader("Blended ranking (L2 x fundamental quality tilt, max ±10%)")
            for _, a in ana.sort_values("final_rank").iterrows():
                d = a["rank_delta"]
                cls = "up" if d >= 3 else "down" if d <= -3 else ""
                arrow = (f"<span class='{cls}'>{'▲' if d > 0 else '▼'} {abs(d)} vs L2 rank</span>" if d
                         else "<span style='color:#9c9c9c'>same rank as L2</span>")
                veto = " <span class='badge' style='border-color:#dc3c3d'>VETOED</span>" if a["vetoed"] else ""
                st.markdown(f"**#{a['final_rank']} {a['symbol']}** {arrow} · L2 {a['l2_score']:.1f} → "
                            f"{a['final_score']:.1f} · quality {fmt(a['quality'])} · AI {a['ai_status']}{veto}",
                            unsafe_allow_html=True)
                with st.expander(f"{a['symbol']}: metrics, findings and Claude JSON"):
                    st.json({"findings": a["findings"], "review": a["review"], "metrics": a["metrics"],
                             "announcements": a["announcements"]}, expanded=False)
        else:
            st.caption("Layer 3 did not run (no candidates, --skip-ai, or no API key). Cards use the L2 score only.")
        c = report["ai_cost"]
        st.caption(f"AI cost this run: {c['input_tokens']:,} in / {c['output_tokens']:,} out tokens ≈ "
                   f"${c['usd']:.3f} ({c['model']})")

        st.subheader("Trade cards")
        sized = [p for p in report["plans"] if p["status"] == "SIZED"]
        if not sized:
            st.info("No trade cards today. A good scan with no valid setup is a reason to wait, not to chase.")
        for p in sized:
            tags = "".join(f"<span class='badge'>{t}</span>" for t in p["tags"])
            zone_hint = (f"Buy zone {p['limit_low']} – {p['entry']} (limit; do not chase above)"
                         if p["setup"] == "BREAKOUT_FRESH" else
                         f"Stop-buy trigger {p['entry']} (SL-limit, limit {p['limit_price']})")
            st.markdown(f"""<div class='card'>
<b style='font-size:1.15rem'>{p['symbol']}</b> &nbsp; <span class='badge'>{p['setup']}</span>
<span class='badge'>Grade {p['grade']}</span> <span class='badge'>{p['sector']}</span> {tags}<br>
{zone_hint} · valid {p['validity_sessions']} sessions · last close {p['close']}<br>
<b>Qty {p['qty']:,}</b> · allocation Rs {p['allocation_inr']:,.0f} · <b>risk Rs {p['risk_inr']:,.0f}</b>
({p['risk_pct_capital']:.2f}% of capital)<br>
Stop <b>{p['stop']}</b> ({p['r_per_share']}/sh = 1R) · T1 <b>{p['t1']}</b> (2R: sell half, stop to breakeven) ·
T2 {p['t2']} (3R reference) · then trail on daily close below 20-EMA (10-EMA after 3R)<br>
Time stop: exit if +1R not reached within {settings.risk.time_stop_sessions} sessions ·
est. costs Rs {p['est_cost_per_share']}/sh · net R:R to T1 {p['net_rr_t1']}
</div>""", unsafe_allow_html=True)
            for w in p["warnings"]:
                st.caption(f"⚠ {w}")
            order = (f"BUY {p['symbol']} NSE CNC qty {p['qty']} | {p['order_type']} | "
                     + (f"limit {p['entry']} (zone low {p['limit_low']})" if p["setup"] == "BREAKOUT_FRESH"
                        else f"trigger {p['entry']} limit {p['limit_price']}")
                     + (f" | after fill: GTT OCO {p['qty'] // 2} sh stop {p['stop']} / target {p['t1']}"
                        f" + GTT single {p['qty'] - p['qty'] // 2} sh stop {p['stop']}" if p["qty"] >= 2
                        else f" | after fill: GTT OCO {p['qty']} sh stop {p['stop']} / target {p['t1']}"))
            st.code(order, language=None)
        st.caption("GTT stops place a LIMIT order when triggered; it may not fill in a gap-down or a lower circuit. "
                   "Check positions every day. Run `python run_preopen.py` at 09:05 IST to drop cards that gapped.")

        skipped = [p for p in report["plans"] if p["status"] == "SKIPPED"]
        if report["vetoed"]:
            st.subheader("Vetoed (fundamental / forensic)")
            st.dataframe(pd.DataFrame(report["vetoed"]), hide_index=True, width="stretch")
        if skipped:
            with st.expander(f"Skipped candidates ({len(skipped)}) with reasons"):
                st.dataframe(pd.DataFrame(skipped)[["symbol", "setup", "score", "skip_reason"]], hide_index=True,
                             width="stretch")

# ============================================================================ page 4
elif page.startswith("4"):
    st.title("Positions & Risk")
    stg = Storage(db_path)
    pos = stg.load_table("positions")
    last = query(db_path, "SELECT o.symbol, o.close FROM ohlcv o JOIN (SELECT symbol, MAX(date) d FROM ohlcv "
                          "GROUP BY symbol) m ON o.symbol = m.symbol AND o.date = m.d", db_key)
    last_px = dict(zip(last["symbol"], last["close"])) if not last.empty else {}
    open_pos = pos[pos["exit_date"].isna() | (pos["exit_date"] == "")] if not pos.empty else pos
    budget = max_open * cap
    if open_pos.empty:
        st.info("No open positions recorded. Record fills below so open risk, sector caps and the drawdown "
                "governor are accurate.")
    else:
        op = open_pos.copy()
        op["last"] = op["symbol"].map(last_px)
        op["open_risk"] = ((op["last"].fillna(op["entry_price"]) - op["stop"]).clip(lower=0) * op["qty"])
        op["pnl_r"] = (op["last"] - op["entry_price"]) / (op["entry_price"] - op["initial_stop"])
        op["sessions_held"] = op["entry_date"].apply(lambda d: int(np.busday_count(pd.Timestamp(d).date(),
                                                                                   date.today())))
        ema = {}
        for sym in op["symbol"]:
            c = query(db_path, "SELECT close FROM ohlcv WHERE symbol = ? ORDER BY date DESC LIMIT 60", db_key, (sym,))
            if len(c) >= 20:
                ema[sym] = float(c["close"][::-1].ewm(span=20, adjust=False).mean().iloc[-1])
        op["ema20"] = op["symbol"].map(ema)
        op["time_stop_due"] = (op["sessions_held"] >= settings.risk.time_stop_sessions) & (op["pnl_r"] < 1)
        st.dataframe(op.round(2), hide_index=True, width="stretch")
        total = float(op["open_risk"].sum())
        st.metric("Open risk", f"Rs {total:,.0f}", f"{total / budget:.0%} of Rs {budget:,.0f} budget",
                  delta_color="off")
        fig = go.Figure(go.Bar(x=op.groupby("sector").size().index, y=op.groupby("sector").size().values,
                               marker_color=BLUE, hovertemplate="%{x}: %{y} positions<extra></extra>"))
        fig.add_hline(y=settings.account.max_per_sector, line_dash="dot", line_color=MUTED,
                      annotation_text="sector cap", annotation_font_color=MUTED)
        st.plotly_chart(plot_layout(fig, 260, "Positions per sector"), width="stretch")

    with st.form("add"):
        st.subheader("Record a fill")
        a1, a2, a3, a4, a5 = st.columns(5)
        sym = a1.text_input("Symbol").strip().upper()
        price = a2.number_input("Fill price", min_value=0.0, step=0.05)
        qty = a3.number_input("Qty", min_value=1, step=1)
        stop = a4.number_input("Stop", min_value=0.0, step=0.05)
        d = a5.date_input("Date", value=date.today())
        if st.form_submit_button("Add position") and sym and price > 0 and stop > 0:
            sector = stg.scalar("SELECT industry FROM universe WHERE symbol = ?", (sym,)) or "Unknown"
            stg.execute("INSERT INTO positions (symbol, sector, entry_date, entry_price, qty, initial_stop, stop) "
                        "VALUES (?, ?, ?, ?, ?, ?, ?)", (sym, sector, d.isoformat(), price, int(qty), stop, stop))
            st.success(f"Recorded {sym}")
            st.cache_data.clear()
            st.rerun()
    if not open_pos.empty:
        with st.form("manage"):
            st.subheader("Update stop / close position")
            ids = {f"{r['id']} · {r['symbol']}": int(r["id"]) for _, r in open_pos.iterrows()}
            pick = st.selectbox("Position", list(ids))
            b1, b2, b3 = st.columns(3)
            new_stop = b1.number_input("New stop (0 = unchanged)", min_value=0.0, step=0.05)
            exit_px = b2.number_input("Exit price (0 = still open)", min_value=0.0, step=0.05)
            exit_d = b3.date_input("Exit date", value=date.today())
            if st.form_submit_button("Save"):
                pid = ids[pick]
                if new_stop > 0:
                    stg.execute("UPDATE positions SET stop = ? WHERE id = ?", (new_stop, pid))
                if exit_px > 0:
                    stg.execute("UPDATE positions SET exit_price = ?, exit_date = ? WHERE id = ?",
                                (exit_px, exit_d.isoformat(), pid))
                st.cache_data.clear()
                st.rerun()

# ============================================================================ page 5
else:
    st.title("Performance")
    st.subheader("Forward journal (the real test)")
    j = query(db_path, "SELECT * FROM signal_journal", db_key)
    if j.empty:
        st.caption("No journal entries yet.")
    else:
        trig = j[(j["triggered"] == 1) & j["outcome_r"].notna() & (j["status"] == "SIZED")]
        closed = trig[~trig["exit_reason"].isin(["OPEN", "PENDING"])]
        m1, m2, m3, m4 = st.columns(4)
        m1.metric("Cards journaled", len(j[j["status"] == "SIZED"]))
        m2.metric("Triggered", len(trig))
        m3.metric("Closed", len(closed))
        m4.metric("Expectancy (R, closed)", fmt(closed["outcome_r"].mean(), 2) if len(closed) else "n/a")
        if len(closed) < 50:
            st.warning(f"Only {len(closed)} closed trades: too few to judge or re-tune anything (need >= 50).")
        allc = j[j["outcome_r"].notna() & (j["triggered"] == 1)]
        if len(allc) >= 10:
            allc = allc.copy()
            allc["decile"] = pd.qcut(allc["score"].rank(method="first"), min(5, len(allc) // 2), labels=False) + 1
            g = allc.groupby("decile")["outcome_r"].agg(["mean", "count"]).reset_index()
            fig = go.Figure(go.Bar(x=g["decile"], y=g["mean"], marker_color=BLUE,
                                   customdata=g["count"], hovertemplate="bucket %{x}: %{y:.2f}R (n=%{customdata})<extra></extra>"))
            fig.update_xaxes(title="Score bucket (1 = lowest)")
            fig.update_yaxes(title="Mean outcome (R)")
            st.plotly_chart(plot_layout(fig, 280, "Outcome by score bucket (all triggered signals)"), width="stretch")
            for by in ("setup", "zone"):
                st.dataframe(allc.groupby(by)["outcome_r"].agg(["mean", "count"]).round(2), width="stretch")
        fr = j[j["ret20"].notna()]
        if not fr.empty:
            st.caption(f"Average 20-session excess return vs Nifty 500 of all journaled candidates: "
                       f"{(fr['ret20'] - fr['bench20']).mean():.2%} (n={len(fr)})")

    st.subheader("Strategy backtest")
    btp = PROJECT_ROOT / "outputs" / mode / "backtest.json"
    bt = load_json(str(btp), _mtime(btp))
    if bt is None:
        st.caption("Run `python run_backtest.py" + (" --demo" if mode == "demo" else "") + "` to populate.")
    else:
        verdict = bt["score_beats_random_p90"]
        (st.success if verdict else st.error)(
            "Score-ranked expectancy " + ("BEATS" if verdict else "does NOT beat") +
            f" the 90th percentile of random selection ({bt['random']['seeds']} seeds).")
        rows = [bt["strategy"], bt["no_gate"]]
        st.dataframe(pd.DataFrame(rows), hide_index=True, width="stretch")
        st.write("Random selection, mean expectancy (R):", round(bt["random"]["expectancy_r_mean"], 3))
        eq = bt["equity"]
        if eq["dates"]:
            fig = go.Figure()
            fig.add_trace(go.Scatter(x=eq["dates"], y=eq["strategy"], name="Strategy (net of costs)",
                                     line=dict(color=BLUE, width=2)))
            if eq["buy_hold"]:
                fig.add_trace(go.Scatter(x=eq["dates"], y=eq["buy_hold"], name="Nifty 500 buy & hold",
                                         line=dict(color=ORANGE, width=2)))
            fig.update_yaxes(title="Rs")
            st.plotly_chart(plot_layout(fig, 340, "Equity curve"), width="stretch")
        if bt.get("oos"):
            st.dataframe(pd.DataFrame({k: v for k, v in bt["oos"].items() if isinstance(v, dict)}).T, width="stretch")
        for k, v in bt.get("by_group", {}).items():
            with st.expander(f"By {k}"):
                st.dataframe(pd.DataFrame(v), width="stretch")
        for n in bt["notes"]:
            st.warning(n)

st.markdown(f"<div class='footer'>{DISCLAIMER} · Report generated {report['generated_at']} · "
            f"data as of {report['as_of']}</div>", unsafe_allow_html=True)
