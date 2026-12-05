"""Pre-open check (09:05-09:10 IST): validate today's trade cards against the pre-open price."""
from __future__ import annotations

import json

import pandas as pd

from swing.cli import base_parser, fail, init
from swing.pipeline import load_latest_report


def classify(plan: dict, price: float | None, gap_atr: float) -> str:
    if price is None or pd.isna(price):
        return "NO_PREOPEN_PRICE"
    if price <= plan["stop"]:
        return "SKIP_BELOW_STOP"
    if plan["setup"] == "BREAKOUT_FRESH":
        return "VALID_LIMIT_WAITING" if price > plan["entry"] else "VALID"
    if price > plan["entry"] + gap_atr * plan["atr"]:
        return "SKIP_GAP_UP"
    return "VALID"


def main() -> int:
    p = base_parser("Pre-open validation of trade cards")
    args = p.parse_args()
    s, storage = init(args)
    report = load_latest_report(s)
    if not report:
        fail("No daily report found. Run run_daily.py first.")
        return 2
    plans = [x for x in report["plans"] if x["status"] == "SIZED"]
    prices: dict[str, float] = {}
    if args.demo:
        print("[DEMO] pre-open prices are not simulated; showing cards as NO_PREOPEN_PRICE")
    else:
        from swing.data.nse_fetcher import NSEFetcher
        try:
            df = NSEFetcher(s.data).preopen()
            prices = dict(zip(df["symbol"], df["preopen_price"]))
        except Exception as exc:  # noqa: BLE001
            print(f"Pre-open data unavailable ({exc}); check manually before placing orders.")
    out = []
    for x in plans:
        px = prices.get(x["symbol"])
        st = classify(x, px, s.risk.gap_skip_atr)
        out.append({"symbol": x["symbol"], "preopen": px, "entry": x["entry"], "stop": x["stop"], "status": st})
        print(f"{x['symbol']:<12} pre-open {px}  entry {x['entry']}  stop {x['stop']}  -> {st}")
    path = s.paths.outputs / ("demo" if args.demo else "live") / report["as_of"] / "preopen.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(out, indent=1, default=str), encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
