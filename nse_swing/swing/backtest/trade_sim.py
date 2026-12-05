"""Bar-by-bar simulation of the trade-card rules. Shared by the strategy backtest and the
forward journal so both measure exactly what the card tells you to do.

Conservative conventions:
- Stop-buy fills at max(trigger, open); skipped if the open gaps > gap_skip_atr * ATR above
  the trigger or opens below the stop.
- Limit-zone orders fill at min(open, zone high) when the low touches the zone.
- On the fill day only the stop is checked (not targets).
- If a bar touches both stop and T1, the stop is assumed to hit first.
- Exits triggered by a close (trail, time stop) execute at the next session's open.
- A gap through the stop exits at the open (worse than the stop).
"""
from __future__ import annotations

from dataclasses import dataclass, field

import pandas as pd

from swing.config import RiskConfig


@dataclass
class Order:
    symbol: str
    signal_date: pd.Timestamp
    setup: str
    trigger: float
    stop: float
    atr: float
    validity: int
    limit_low: float | None = None
    sessions_waited: int = 0

    @property
    def is_limit(self) -> bool:
        return self.setup == "BREAKOUT_FRESH"


def try_fill(order: Order, o: float, h: float, low: float, gap_skip_atr: float) -> tuple[str, float | None]:
    """Returns ("FILL", price) / ("WAIT", None) / ("CANCEL", None)."""
    if any(pd.isna(x) for x in (o, h, low)):
        return "WAIT", None
    if o <= order.stop:
        return "CANCEL", None
    if order.is_limit:
        if low <= order.trigger:
            return "FILL", min(o, order.trigger)
        return "WAIT", None
    if o > order.trigger + gap_skip_atr * order.atr:
        return "CANCEL", None
    if h >= order.trigger:
        return "FILL", max(order.trigger, o)
    return "WAIT", None


@dataclass
class Exit:
    date: pd.Timestamp
    price: float
    fraction: float
    reason: str


@dataclass
class PositionSim:
    symbol: str
    entry_date: pd.Timestamp
    entry: float
    initial_stop: float
    rcfg: RiskConfig
    setup: str = ""
    stop: float = 0.0
    remaining: float = 1.0
    t1_hit: bool = False
    held: int = 0
    max_close: float = 0.0
    exit_next_open: str | None = None
    exits: list[Exit] = field(default_factory=list)

    def __post_init__(self) -> None:
        self.stop = self.initial_stop
        self.max_close = self.entry

    @property
    def r(self) -> float:
        return self.entry - self.initial_stop

    @property
    def t1(self) -> float:
        return self.entry + self.rcfg.t1_r * self.r

    @property
    def closed(self) -> bool:
        return self.remaining <= 1e-9

    def _exit(self, d: pd.Timestamp, price: float, frac: float, reason: str) -> None:
        frac = min(frac, self.remaining)
        self.exits.append(Exit(d, float(price), frac, reason))
        self.remaining -= frac

    def on_fill_day(self, d: pd.Timestamp, low: float, close: float) -> None:
        if low <= self.stop:
            self._exit(d, self.stop, self.remaining, "STOP_FILL_DAY")
        else:
            self.max_close = max(self.max_close, close)

    def step(self, d: pd.Timestamp, o: float, h: float, low: float, c: float,
             ema10: float, ema20: float) -> None:
        if self.closed or pd.isna(o):
            return
        self.held += 1
        if self.exit_next_open:
            self._exit(d, o, self.remaining, self.exit_next_open)
            return
        if o <= self.stop:
            self._exit(d, o, self.remaining, "GAP_STOP" if not self.t1_hit else "GAP_TRAIL_STOP")
            return
        if low <= self.stop:
            self._exit(d, self.stop, self.remaining, "STOP" if not self.t1_hit else "BREAKEVEN_STOP")
            return
        if not self.t1_hit and h >= self.t1:
            self._exit(d, max(self.t1, o), self.rcfg.t1_exit_fraction, "T1")
            self.t1_hit = True
            self.stop = max(self.stop, self.entry)
        self.max_close = max(self.max_close, c)
        if self.t1_hit:
            fast = self.max_close >= self.entry + self.rcfg.fast_trail_r * self.r
            trail = ema10 if fast else ema20
            if pd.notna(trail) and c < trail:
                self.exit_next_open = "TRAIL_EMA10" if fast else "TRAIL_EMA20"
        elif (self.held >= self.rcfg.time_stop_sessions and
              self.max_close < self.entry + self.rcfg.time_stop_min_r * self.r):
            self.exit_next_open = "TIME_STOP"

    def gross_r(self, mark: float | None = None) -> float:
        val = sum(e.fraction * (e.price - self.entry) for e in self.exits)
        if mark is not None and self.remaining > 0:
            val += self.remaining * (mark - self.entry)
        return val / self.r if self.r > 0 else 0.0

    def exit_reason(self) -> str:
        return self.exits[-1].reason if self.exits else "OPEN"


def simulate_order(order: Order, bars: pd.DataFrame, rcfg: RiskConfig,
                   cost_per_share: float = 0.0) -> dict:
    """Simulate a single order on `bars` (sessions after the signal; columns open, high, low,
    close, ema10, ema20). Returns a summary dict for the journal."""
    pos: PositionSim | None = None
    for d, b in bars.iterrows():
        if pos is None:
            order.sessions_waited += 1
            status, px = try_fill(order, b["open"], b["high"], b["low"], rcfg.gap_skip_atr)
            if status == "CANCEL":
                return {"triggered": 0, "exit_reason": "CANCELLED_GAP"}
            if status == "FILL":
                pos = PositionSim(order.symbol, d, float(px), order.stop, rcfg, setup=order.setup)
                pos.on_fill_day(d, b["low"], b["close"])
                continue
            if order.sessions_waited >= order.validity:
                return {"triggered": 0, "exit_reason": "NOT_TRIGGERED"}
            continue
        pos.step(d, b["open"], b["high"], b["low"], b["close"], b.get("ema10"), b.get("ema20"))
        if pos.closed:
            break
    if pos is None:
        return {"triggered": 0, "exit_reason": "PENDING"}
    mark = float(bars["close"].iloc[-1]) if not pos.closed else None
    net = pos.gross_r(mark) - (cost_per_share / pos.r if pos.r > 0 else 0.0)
    return {"triggered": 1, "fill_date": f"{pos.entry_date:%Y-%m-%d}", "fill_price": round(pos.entry, 2),
            "outcome_r": round(net, 3), "exit_reason": pos.exit_reason() if pos.closed else "OPEN"}
