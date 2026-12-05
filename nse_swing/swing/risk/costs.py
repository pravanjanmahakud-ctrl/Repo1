"""Indian equity delivery cost stack (brokerage, STT, exchange, SEBI, stamp, GST, DP, slippage)."""
from __future__ import annotations

from dataclasses import dataclass

from swing.config import CostConfig


@dataclass(frozen=True)
class CostBreakdown:
    brokerage: float
    stt: float
    exchange: float
    sebi: float
    stamp: float
    gst: float
    dp: float
    slippage: float

    @property
    def total(self) -> float:
        return (self.brokerage + self.stt + self.exchange + self.sebi + self.stamp + self.gst
                + self.dp + self.slippage)

    @property
    def statutory(self) -> float:
        return self.total - self.slippage


def _brokerage(value: float, cfg: CostConfig) -> float:
    pct = value * cfg.brokerage_pct
    if cfg.brokerage_per_order_inr > 0:
        return min(cfg.brokerage_per_order_inr, pct) if pct > 0 else cfg.brokerage_per_order_inr
    return pct


def slippage_rate(median_turnover_inr: float | None, cfg: CostConfig) -> float:
    if median_turnover_inr is not None and median_turnover_inr < cfg.illiquid_turnover_cr * 1e7:
        return cfg.slippage_pct_per_side_illiquid
    return cfg.slippage_pct_per_side


def round_trip_costs(entry: float, exit_: float, qty: int, cfg: CostConfig,
                     median_turnover_inr: float | None = None) -> CostBreakdown:
    """Costs in INR for buying `qty` at `entry` and selling at `exit_` (delivery)."""
    buy, sell = entry * qty, exit_ * qty
    brok = _brokerage(buy, cfg) + _brokerage(sell, cfg)
    stt = (buy + sell) * cfg.stt_pct
    exch = (buy + sell) * cfg.exchange_txn_pct
    sebi = (buy + sell) / 1e7 * cfg.sebi_fee_per_crore
    stamp = buy * cfg.stamp_duty_buy_pct
    gst = (brok + exch + sebi) * cfg.gst_pct
    dp = cfg.dp_charge_per_sell_inr * (1 + cfg.gst_pct)
    slip = (buy + sell) * slippage_rate(median_turnover_inr, cfg)
    return CostBreakdown(brok, stt, exch, sebi, stamp, gst, dp, slip)


def cost_per_share_estimate(price: float, cfg: CostConfig, median_turnover_inr: float | None = None,
                            qty_hint: int = 100) -> float:
    """Approximate round-trip cost per share at `price` (used for net R:R before qty is known)."""
    return round_trip_costs(price, price, qty_hint, cfg, median_turnover_inr).total / qty_hint
