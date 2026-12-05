"""Layer 1 only: compute today's deployment gate, optionally with the gate backtest."""
from __future__ import annotations

import json

from swing import DISCLAIMER
from swing.backtest.gate_backtest import run_gate_backtest
from swing.cli import base_parser, fail, init
from swing.data.panel import load_panel
from swing.risk.portfolio import drawdown_governor
from swing.signals.regime import build_gate_result, compute_regime, market_series


def main() -> int:
    p = base_parser("Market regime (deployment) gate")
    p.add_argument("--backtest", action="store_true", help="Also run the gate backtest")
    args = p.parse_args()
    s, storage = init(args)
    try:
        panel = load_panel(storage, s.data)
    except RuntimeError as exc:
        fail(str(exc))
        return 2
    rf = compute_regime(panel, s.gate)
    gov = drawdown_governor(storage.load_table("positions"), s.account, s.gate)
    g = build_gate_result(rf, s.gate, governor=gov)
    print(json.dumps(g.to_dict(), indent=1, default=str))
    if args.backtest:
        inst = panel.indices.get("NIFTYBEES")
        name = "NIFTYBEES"
        if inst is None or inst["close"].notna().sum() < 300:
            mkt, name = market_series(panel)
            o, c = mkt, mkt
            extra = ["NIFTYBEES unavailable: using the index close for both open and close (no overnight split)."]
        else:
            o, c, extra = inst["open"], inst["close"], []
        bt = run_gate_backtest(rf.scores, rf.shock, o, c, s.gate, s.backtest, name, extra)
        print(bt.per_zone.to_string(index=False))
        print(json.dumps(bt.summary, indent=1))
        print(bt.sensitivity.to_string(index=False))
        for w in bt.warnings:
            print("WARNING:", w)
    print(DISCLAIMER)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
