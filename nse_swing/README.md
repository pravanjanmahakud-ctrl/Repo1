# NSE Swing Selector

A three-layer decision-support tool for swing trades (holding time: days to a few weeks) in NSE stocks.

1. **Layer 1, Market Gate.** This layer decides whether to trade at all and how big. It blends six market signals into a 0-100 score:
   - Nifty trend
   - Breadth
   - Breakout follow-through
   - India VIX
   - Small/mid-cap risk appetite
   - FII flows and USD/INR

   The score maps to a zone: FULL (1.0x size), REDUCED (0.5x size) or DEFENSIVE (no new entries). Hysteresis stops the zone from flipping every day. A shock day drops the zone one step at once.
2. **Layer 2, Scanner.** This layer covers the Nifty 500, after liquidity, circuit, series and surveillance filters. It ranks stocks on four factors:
   - Relative strength
   - Accumulation (volume and NSE delivery data)
   - Trend and contraction
   - Proximity to the 52-week high

   A stock becomes a trade card only if it has a concrete entry setup today: BREAKOUT, BREAKOUT_FRESH or PULLBACK.
3. **Layer 3, Fundamentals and forensic veto, plus a Claude review.** Deterministic red-flag checks run first:
   - Pledge
   - Cash conversion
   - Leverage
   - Receivables
   - Other income
   - Auditor events

   An optional Claude review then scores quality. Quality can move a stock's score by at most ±10%. It never creates a trade.

Every card is sized by the **risk engine**:
- Risk is 1% of capital per trade.
- The stop is 1-2.5 ATR and at most 8% below entry.
- Net reward-to-risk must be at least 1.5 to the first target, after the full Indian cost stack (STT, stamp duty, exchange, SEBI, GST, DP charge, slippage).
- Portfolio caps: 15% per position, 6% total open risk, 3 positions per sector, 2% of average daily turnover.

> **Disclaimer.** Decision support only. Not investment advice and not a SEBI-registered research
> recommendation. Markets carry risk of loss; past or simulated performance does not guarantee future
> results. Verify every level and cost with your broker before trading. (Shown in the dashboard and in
> every export.)

## Setup

The app needs Python 3.11 or newer.

```bash
cd nse_swing
```

```bash
python -m venv .venv
```

```bash
source .venv/bin/activate        # Windows: .venv\Scripts\activate
```

```bash
pip install -r requirements.txt
```

```bash
cp .env.example .env             # then edit capital / risk
```

The Claude review is optional. Without credentials, Layer 3 still runs the deterministic vetoes and marks the AI part `AI_UNAVAILABLE`. You have two ways to give it credentials:
- Run `ant auth login` (browser sign-in, no key to copy).
- Set `ANTHROPIC_API_KEY` in `.env`.

The Claude call uses server-side refusal fallback by default. Set `ClaudeConfig.use_server_fallback = False` in `swing/config.py` to turn it off.

### Try it without the network (demo)

```bash
python run_daily.py --demo
```

```bash
streamlit run app.py
```

Demo mode uses synthetic prices in a separate database (`data/demo_cache.db`) and shows a yellow banner on every page. **Never trade from demo numbers.**

### First real run

```bash
python run_daily.py
```

The first run backfills about 6 years of prices from Yahoo for the Nifty 500 plus indices, and about 90 sessions of NSE bhavcopy and delivery files. This takes a while. Later runs are incremental. Watch `logs/swing.log` during the first few runs. NSE changes its site and endpoints without notice (see Known limitations).

## Daily schedule (IST)

| When | Command | What it does |
|---|---|---|
| ~20:00 on trading days | `python run_daily.py` | Refreshes data after the NSE files are published (~18:00-19:00), then runs the gate, scanner, risk engine and Layer 3. Writes `outputs/live/<date>/` and the journal. |
| 09:05 next morning | `python run_preopen.py` | Checks each card against the pre-open price: VALID, SKIP_GAP_UP (gap above 0.5 ATR past the trigger), SKIP_BELOW_STOP, VALID_LIMIT_WAITING or NO_PREOPEN_PRICE. |
| Weekly | `python run_macro_gate.py --backtest` and `python run_backtest.py --seeds 20` | Re-checks that the gate and the score still beat their benchmarks. |

`run_daily.py` exits with 0 when every source is OK, 1 when it completed with PARTIAL/STALE data (check the badges) and 2 when it failed. If today's NSE files are not published yet, it retries every 15 minutes until 22:00 IST; `--no-wait` turns that off.

Other entry points:
- `run_scanner.py` runs layers 1-2 on cached data.
- `run_analysis.py --scan-and-analyze` runs layers 1-3 on cached data.
- `run_macro_gate.py` runs the gate only.

All of them accept `--demo` and `-v`.

### cron (Linux/macOS)

```cron
CRON_TZ=Asia/Kolkata
0 20 * * 1-5  cd /path/to/nse_swing && .venv/bin/python run_daily.py   >> logs/cron.log 2>&1
5 9  * * 1-5  cd /path/to/nse_swing && .venv/bin/python run_preopen.py >> logs/cron.log 2>&1
```

Running on an NSE holiday is harmless: the run works out the latest completed session from the NSE holiday list and re-processes it.

### Windows Task Scheduler

```bat
schtasks /Create /TN "NSE Swing daily" /SC WEEKLY /D MON,TUE,WED,THU,FRI /ST 20:00 ^
  /TR "C:\path\to\nse_swing\.venv\Scripts\python.exe C:\path\to\nse_swing\run_daily.py"
schtasks /Create /TN "NSE Swing preopen" /SC WEEKLY /D MON,TUE,WED,THU,FRI /ST 09:05 ^
  /TR "C:\path\to\nse_swing\.venv\Scripts\python.exe C:\path\to\nse_swing\run_preopen.py"
```

Set **Start in** to the `nse_swing` folder. These times assume the PC clock is in IST.

## Configuration

Every threshold lives in `swing/config.py`, as frozen dataclasses:

| Dataclass | Covers |
|---|---|
| `GateConfig` | Signal weights, zone bands, hysteresis, shock rules |
| `ScannerConfig` | Filters, factor weights, grades |
| `SetupConfig` | Pivots, contraction |
| `RiskConfig` | Stops, targets, time stop, gap skip |
| `CostConfig` | Brokerage and taxes |
| `VetoConfig` | Forensic thresholds |
| `BacktestConfig` | Backtest settings |

Account settings come from `.env`. The dashboard sidebar can override capital and risk for a single run ("Recompute").

Put market-wide events (RBI policy, Budget, FOMC, election results) in `events.yaml`. An event inside the next two sessions caps size at 0.5x. Dates are never invented: the file ships empty.

## Data sources

| Data | Source | Notes |
|---|---|---|
| Universe | NSE `ind_nifty500list.csv` | Refreshed weekly. |
| Daily OHLCV | yfinance, `auto_adjust=False` | Reconciled with the NSE bhavcopy. A close mismatch over 0.5% uses the NSE bar. |
| Delivery % | NSE `sec_bhavdata_full` | The MTO `.DAT` file is the fallback. |
| FII/DII flows, price bands, ASM/GSM, corporate actions, board meetings, holidays, pre-open, option-chain PCR | NSE JSON/CSV endpoints | Each one is optional. If one is missing, its filter is reported as **NOT applied**. It is never silently assumed. |
| Fundamentals | Screener.in public page, with yfinance as fallback | Cached and refreshed after each results date. |

Freshness badges in the sidebar show the source and date of each dataset: OK, PARTIAL, STALE or FAILED.

## Tests

```bash
python -m pytest -q
```

The tests never touch the network. They use fixtures in `tests/fixtures/` and synthetic markets. Key guarantees covered:
- No look-ahead: signals are unchanged when the future is truncated or scrambled.
- Hysteresis and shock rules behave as specified.
- Cost-aware R:R and portfolio caps hold.
- Fill, gap, stop and target simulation is correct.
- The Claude schema, retry and cache logic works, with no `temperature` parameter.
- The end-to-end demo pipeline runs.

## Backtests: what they do and do not prove

- **Gate backtest** (`run_macro_gate.py --backtest`) trades NIFTYBEES by zone. It handles the change day correctly (overnight vs intraday), earns a cash yield when out of the market and pays a switch cost. It reports per-zone forward returns and a sensitivity table.
- **Strategy backtest** (`run_backtest.py`) replays the full rules with costs. It compares score-ranked selection against **random selection among stocks with the same setup**. If the score does not beat the random 90th percentile, the dashboard says so in red.
- **Survivorship bias.** Both backtests use today's Nifty 500 list, which flatters results. Treat them as a sanity check. The forward journal (Performance page, at least 50 closed trades) is the real test.

## Known limitations

- **NSE scraping is fragile.** NSE needs browser headers and cookies, rate-limits, and changes endpoints. The fetcher retries with backoff and degrades to STALE/PARTIAL, but a site change can break a parser until it is updated.
- **Survivorship bias** in the backtests (see above). The Nifty 500 gate breadth is also computed on current constituents.
- The **gate backtest uses a proxy composite.** Historical PCR and some flow data are unavailable, and missing weights are renormalised.
- **Screener.in terms of use.** Fundamentals scraping is for personal use. Respect their terms and rate limits. The default is one request every 2 seconds, cached for 30 days.
- **Costs are approximate.** Brokerage differs by broker, and slippage is modelled, not measured. Check the cost line on each card against your contract notes.
- **Pledge and bank capital adequacy are often unavailable** from free sources. They show as INFO ("not checked"), never as a pass.
- yfinance is unofficial and can return gaps or late data. That is why prices are reconciled with the bhavcopy and validated (missing bars, unexplained jumps).
- This tool does not place orders. You place them with your broker; see `HOW_TO_READ.md`.
