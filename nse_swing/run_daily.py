"""Daily run (about 20:00 IST, after NSE publishes EOD files):
data refresh -> gate -> scanner -> analysis -> sizing -> journal -> outputs.

Exit code 0 = all sources OK, 1 = completed with PARTIAL/STALE data, 2 = failed.
"""
from __future__ import annotations

import logging
import time

from swing import DISCLAIMER
from swing.cli import base_parser, fail, init
from swing.data.calendar import now_ist
from swing.pipeline import refresh_data, run_daily

log = logging.getLogger("swing")


def refresh_until_ready(s, storage, wait: bool) -> dict[str, str]:
    """NSE files often land late. Retry until today's bhavcopy is in or the IST deadline passes."""
    status = refresh_data(s, storage)
    while (wait and status.get("bhavcopy_delivery") != "OK"
           and now_ist().hour < s.data.readiness_deadline_hour_ist):
        log.warning("NSE EOD files not ready; retrying in %d min", s.data.readiness_retry_minutes)
        time.sleep(s.data.readiness_retry_minutes * 60)
        status = refresh_data(s, storage)
    return status


def main() -> int:
    p = base_parser("NSE swing selector: full daily run")
    p.add_argument("--skip-refresh", action="store_true", help="Use cached data only")
    p.add_argument("--skip-ai", action="store_true", help="Skip Layer 3 (fundamentals + Claude)")
    p.add_argument("--no-wait", action="store_true",
                   help="Do not retry while today's NSE files are missing (default: retry until 22:00 IST)")
    args = p.parse_args()
    s, storage = init(args)
    status: dict[str, str] = {}
    if not args.demo and not args.skip_refresh:
        try:
            status = refresh_until_ready(s, storage, wait=not args.no_wait)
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
