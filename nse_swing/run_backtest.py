"""Strategy backtest: full rules vs random selection vs no-gate, plus out-of-sample split.

Results are saved to outputs/<mode>/backtest.json for the dashboard.
"""
from __future__ import annotations

import json

from swing import DISCLAIMER
from swing.backtest.gate_backtest import run_gate_backtest
from swing.backtest.strategy_backtest import oos_split, random_benchmark, run_strategy_backtest
from swing.cli import base_parser, fail, init
from swing.data.panel import load_panel
from swing.signals.regime import compute_regime, market_series
from swing.signals.stock_factors import compute_stock_signals


def main() -> int:
    p = base_parser("Strategy + gate backtest")
    p.add_argument("--seeds", type=int, default=None, help="Random-selection benchmark seeds")
    args = p.parse_args()
    s, storage = init(args)
    try:
        panel = load_panel(storage, s.data)
    except RuntimeError as exc:
        fail(str(exc))
        return 2
    rf = compute_regime(panel, s.gate)
    ss = compute_stock_signals(panel, s.scanner, s.setups)
    notes = ["Price-only variant where delivery history is missing." if not ss.delivery_available else
             "Delivery used only on dates where it was backfilled.",
             "Survivorship bias: current Nifty 500 list applied to all past dates.",
             "Live-only filters (surveillance, price bands, results blackout) cannot be replayed historically."]
    main_bt = run_strategy_backtest(panel, ss, rf.zone, s, label="score-ranked, gated")
    no_gate = run_strategy_backtest(panel, ss, rf.zone, s, use_gate=False, label="score-ranked, no gate")
    rnd = random_benchmark(panel, ss, rf.zone, s, args.seeds or s.backtest.random_seeds)
    mkt, _ = market_series(panel)
    bh = mkt.loc[main_bt.equity.index] if len(main_bt.equity) else mkt
    inst = panel.indices.get("NIFTYBEES")
    if inst is not None and inst["close"].notna().sum() > 300:
        gbt = run_gate_backtest(rf.scores, rf.shock, inst["open"], inst["close"], s.gate, s.backtest)
    else:
        gbt = run_gate_backtest(rf.scores, rf.shock, mkt, mkt, s.gate, s.backtest, "NIFTY500",
                                ["NIFTYBEES unavailable: index close used for open and close."])
    out = {
        "demo": s.demo, "notes": notes,
        "strategy": main_bt.summary, "no_gate": no_gate.summary,
        "random": {"seeds": len(rnd), "expectancy_r_mean": float(rnd["expectancy_r"].mean()),
                   "expectancy_r_p90": float(rnd["expectancy_r"].quantile(0.9)),
                   "cagr_mean": float(rnd["cagr"].mean())},
        "score_beats_random_p90": bool(main_bt.summary.get("expectancy_r", -99) > rnd["expectancy_r"].quantile(0.9)),
        "oos": oos_split(main_bt, s.backtest.oos_months),
        "by_group": {k: json.loads(v.to_json()) for k, v in main_bt.by_group.items()},
        "equity": {"dates": [f"{d:%Y-%m-%d}" for d in main_bt.equity.index],
                   "strategy": main_bt.equity.round(2).tolist(),
                   "buy_hold": (bh / bh.iloc[0] * s.account.capital_inr).round(2).tolist() if len(bh) else []},
        "gate": {"summary": gbt.summary, "per_zone": json.loads(gbt.per_zone.to_json(orient="records")),
                 "sensitivity": json.loads(gbt.sensitivity.to_json(orient="records")), "warnings": gbt.warnings,
                 "instrument": gbt.instrument},
    }
    path = s.paths.outputs / ("demo" if s.demo else "live") / "backtest.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(out, indent=1, default=str), encoding="utf-8")
    print(json.dumps({k: out[k] for k in ("strategy", "no_gate", "random", "score_beats_random_p90", "oos")},
                     indent=1, default=str))
    for n in notes + gbt.warnings:
        print("NOTE:", n)
    print(DISCLAIMER)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
