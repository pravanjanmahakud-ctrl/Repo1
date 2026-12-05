"""Daily run (about 20:00 IST, after NSE publishes EOD files):
data refresh -> gate -> scanner -> analysis -> sizing -> journal -> outputs.

Exit code 0 = all sources OK, 1 = completed with PARTIAL/STALE data, 2 = failed.
"""
from __future__ import annotations

from swing import DISCLAIMER
from swing.cli import base_parser, fail, init
from swing.pipeline import refresh_data, run_daily


def main() -> int:
    p = base_parser("NSE swing selector: full daily run")
    p.add_argument("--skip-refresh", action="store_true", help="Use cached data only")
    p.add_argument("--skip-ai", action="store_true", help="Skip Layer 3 (fundamentals + Claude)")
    args = p.parse_args()
    s, storage = init(args)
    status: dict[str, str] = {}
    if not args.demo and not args.skip_refresh:
        try:
            status = refresh_data(s, storage)
        except Exception as exc:  # noqa: BLE001
            fail(f"Data refresh failed: {exc}")
    try:
        report = run_daily(s, storage, skip_ai=args.skip_ai)
    except Exception as exc:  # noqa: BLE001
        fail(f"Daily run failed: {exc}")
        return 2
    g = report.gate
    print(("[DEMO - SYNTHETIC DATA] " if report.demo else "") + f"As of {report.as_of}: zone {g['zone']} "
          f"(score {g['smoothed']}), size multiplier {g['multiplier']}x")
    sized = [x for x in report.plans if x["status"] == "SIZED"]
    for x in sized:
        print(f"  {x['symbol']:<12} {x['setup']:<15} grade {x['grade']}  {x['order_type']} @ {x['entry']}"
              f"  stop {x['stop']}  T1 {x['t1']}  qty {x['qty']}  risk Rs {x['risk_inr']:,.0f}")
    if not sized:
        print("  No trade cards today.")
    for w in report.warnings:
        print(f"  ! {w}")
    print(DISCLAIMER)
    partial = any(v not in ("OK", "DEMO", "UNAVAILABLE") for v in status.values())
    return 1 if partial else 0


if __name__ == "__main__":
    raise SystemExit(main())
