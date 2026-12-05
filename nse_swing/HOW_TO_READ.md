# How to read the output

> Decision support only. Not investment advice and not a SEBI-registered research recommendation.
> Verify every level and cost with your broker before trading.

## 1. Start with the Market Gate

The gate answers one question: **should I open new swing trades at all, and at what size?**

| Zone | Score (smoothed) | Size | Max new cards | What it means |
|---|---|---|---|---|
| FULL DEPLOY | 70 or more | 1.0x | 10 | Trend, breadth and follow-through agree. Breakouts tend to work. |
| REDUCED | 40-69 | 0.5x | 5, only grade A with score ≥ 70 | Mixed market. Trade only the best, at half size. |
| DEFENSIVE | below 40 | 0x | 0 | Breakouts fail more often than they work. **No new entries.** Manage open positions and tighten stops. Use the RS-leaders list as a watchlist for the next upturn. |

Things that can change the size:
- **Hysteresis.** The zone moves up only after 3 closes in the higher band, and down after 2 closes. A shock day (Nifty −3% or India VIX +20%) drops it one zone immediately. A score of 71 the day after 65 can therefore still read REDUCED. That is deliberate.
- **Events** in `events.yaml` within the next sessions (RBI policy, Budget, FOMC, election results) cap size at 0.5x.
- **Drawdown governor.** Your journal drawdown of 8% or more, or 4 losses in a row, halves the size. A drawdown of 15% or more stops new entries until you review.
- The **signal tiles** show why the zone is what it is. A signal marked UNAVAILABLE has its weight spread over the others. It is never filled with a guess. PCR is shown for information only.

## 2. Scanner: candidates vs trade cards

The scanner ranks every stock that passed the hard filters on four factors:
- Relative strength
- Accumulation and delivery
- Trend and contraction
- 52-week-high proximity

The result is the **L2 score** (0-100).

**A high score is not a buy.** A stock becomes a trade card only when it also has a defined
entry today:

- **BREAKOUT.** The stock is still under a valid pivot after a tight base. The entry is a stop-buy just above the pivot.
- **BREAKOUT_FRESH.** The stock broke out today on volume but closed close to the pivot. The entry is a limit order back toward the pivot. Do not chase.
- **PULLBACK.** A leader has pulled back quietly to its 10/20-day EMA. The entry is a stop-buy above the pullback high, so it fills only if buyers return.

Stocks in "no setup" or "extended" lists are watchlist names. They have no level where your risk is small and defined, and buying them anyway turns a tested process into a guess.

Warnings at the top (for example "Surveillance lists unavailable: filter NOT applied") mean that check was **not done**. Do it yourself before placing the order.

## 3. The trade card

```
DEMO007  PULLBACK  Grade B  Metals & Mining
Stop-buy trigger 1438.09 (SL-limit, limit 1442.4) · valid 2 sessions · last close 1418.34
Qty 104 · allocation Rs 149,561 · risk Rs 4,261 (0.43% of capital)
Stop 1397.12 (40.97/sh = 1R) · T1 1520.02 (2R) · T2 1560.99 (3R reference)
Time stop: exit if +1R not reached within 15 sessions · est. costs Rs 6.42/sh · net R:R to T1 1.59
```

The fields:

| Field | Meaning |
|---|---|
| Trigger / limit | Place an **SL-limit buy**: trigger = entry, limit = the limit shown (entry + 0.3%). For BREAKOUT_FRESH, place a plain **limit buy** inside the zone shown. |
| Valid N sessions | If the order has not filled by then, cancel it. The setup is stale. |
| Qty | Already sized: 1% risk × gate multiplier, then capped by 15% position size, 2% of daily turnover, 6% total open risk and 3 per sector. "Size capped by" tells you which cap was binding. |
| 1R | Entry minus stop, per share. All targets and results are counted in R. |
| Net R:R to T1 | After STT, stamp duty, exchange, SEBI, GST, DP charge and slippage. Plans below 1.5 go to the Skipped list instead of becoming cards. |
| Tags | `RESULTS_IN_WINDOW`, `EARNINGS_GAP`, `EX_DATE_IN_WINDOW` and `FNO_BAN` are reasons for extra care, not automatic rejections. |

The card's quality ranking (Trade Plans page) can move a stock up or down by at most 10% of its score, based on fundamentals and the Claude review. ▲/▼ shows the change vs the pure L2 rank. **VETOED** stocks failed a forensic check (pledge, cash conversion, leverage, auditor resignation and others). Do not trade them, whatever the chart says.

## 4. Placing the orders (the evening before)

1. **At 20:00**, read the cards. Place each order as an **SL-limit buy, CNC (delivery)**, using the copyable order line on the card.
2. **At 09:05**, run `python run_preopen.py`. Cancel any card it marks:
   - `SKIP_GAP_UP`: the stock opened more than 0.5 ATR above the trigger, so your risk would be bigger than planned.
   - `SKIP_BELOW_STOP`: the setup is broken before it started.
3. **When the buy fills**, immediately place the protective orders:
   - a **GTT OCO** for half the quantity: stop-loss at the stop, target at T1;
   - a **GTT single** (stop-loss) for the other half at the stop.

   The order line on the card spells out both quantities.

A GTT stop sends a **limit** order when triggered. In a gap-down or a lower circuit it may not fill. Check your open positions every evening.

## 5. Managing the trade

| Situation | Action |
|---|---|
| T1 (2R) hit | Half is sold by the OCO. **Move the stop on the remaining half to your entry price** (breakeven). |
| Above T1 | Trail: exit the rest on a **daily close** below the 20-day EMA. After +3R, use the 10-day EMA instead. T2 is a reference point, not a hard exit. |
| 15 sessions and never reached +1R | **Time stop.** Exit at the next open. Dead money is a cost, and the setup has not worked. |
| Stop hit | Exit. Do not widen the stop and do not average down. |
| Results announced while you hold | Decide before the date. The card's `RESULTS_IN_WINDOW` tag warned you. |
| Gate turns DEFENSIVE | No new entries. Existing trades keep their stops. Consider tightening to the 10-day EMA. |

Record each fill and exit on the **Positions & Risk** page. The open-risk total and the drawdown governor use it.

## 6. Performance page

- **Forward journal.** Every card is recorded and later checked against what the price actually did. This is the real test. Do not change any thresholds before you have **at least 50 closed trades**.
- **Strategy backtest.** If the red box says the score does not beat random selection among stocks with the same setup, the ranking adds nothing over the setup rules alone in that period. Treat it as a reason for caution, not for tweaking parameters until the box turns green.
- Backtests use today's Nifty 500 list (survivorship bias). Expect live results to be worse.
