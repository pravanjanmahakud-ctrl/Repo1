"""All thresholds, weights, URLs and cost rates. Nothing numeric is hard-coded elsewhere.

Values are *defaults*, not truths. Revisit them only with backtest evidence and at least
50 triggered trades in the forward journal.
"""
from __future__ import annotations

import os
from dataclasses import dataclass, field, replace
from pathlib import Path

from dotenv import load_dotenv

PROJECT_ROOT = Path(__file__).resolve().parent.parent


@dataclass(frozen=True)
class Paths:
    root: Path = PROJECT_ROOT
    db: Path = PROJECT_ROOT / "data" / "market_cache.db"
    demo_db: Path = PROJECT_ROOT / "data" / "demo_cache.db"
    logs: Path = PROJECT_ROOT / "logs"
    outputs: Path = PROJECT_ROOT / "outputs"
    events_file: Path = PROJECT_ROOT / "events.yaml"


@dataclass(frozen=True)
class AccountConfig:
    capital_inr: float = 1_000_000.0
    risk_per_trade_pct: float = 0.01
    max_position_pct: float = 0.15
    max_open_risk_pct: float = 0.06
    max_per_sector: int = 3
    max_adtv_participation_pct: float = 0.02


@dataclass(frozen=True)
class ClaudeConfig:
    api_key: str | None = None
    model: str = "claude-opus-5-5"
    max_tokens: int = 4000
    effort: str = "medium"
    use_server_fallback: bool = True
    fallback_beta: str = "server-side-fallback-2026-07-01"
    prompt_version: str = "v2.0"
    # USD per million tokens, for cost tracking only. Update when pricing changes.
    price_input_per_mtok: float = 4.0
    price_output_per_mtok: float = 20.0
    max_missing_fraction: float = 0.30


@dataclass(frozen=True)
class NSEUrls:
    home: str = "https://www.nseindia.com"
    nifty500_list: tuple[str, ...] = (
        "https://nsearchives.nseindia.com/content/indices/ind_nifty500list.csv",
        "https://archives.nseindia.com/content/indices/ind_nifty500list.csv",
    )
    sec_bhavdata_full: str = "https://nsearchives.nseindia.com/products/content/sec_bhavdata_full_{ddmmyyyy}.csv"
    udiff_bhavcopy: str = "https://nsearchives.nseindia.com/content/cm/BhavCopy_NSE_CM_0_0_0_{yyyymmdd}_F_0000.csv.zip"
    mto: str = "https://nsearchives.nseindia.com/archives/equities/mto/MTO_{ddmmyyyy}.DAT"
    price_bands: str = "https://nsearchives.nseindia.com/content/equities/sec_list.csv"
    fii_dii: str = "https://www.nseindia.com/api/fiidiiTradeReact"
    asm: str = "https://www.nseindia.com/api/reportASM"
    gsm: str = "https://www.nseindia.com/api/reportGSM"
    esm: str = "https://www.nseindia.com/api/reportESM"
    holidays: str = "https://www.nseindia.com/api/holiday-master?type=trading"
    corp_actions: str = "https://www.nseindia.com/api/corporates-corporateActions?index=equities&from_date={frm}&to_date={to}"
    board_meetings: str = "https://www.nseindia.com/api/corporate-board-meetings?index=equities&from_date={frm}&to_date={to}"
    announcements: str = "https://www.nseindia.com/api/corporate-announcements?index=equities&symbol={symbol}&from_date={frm}&to_date={to}"
    preopen: str = "https://www.nseindia.com/api/market-data-pre-open?key=ALL"
    option_chain: tuple[str, ...] = (
        "https://www.nseindia.com/api/option-chain-indices?symbol=NIFTY",
    )
    screener_company: str = "https://www.screener.in/company/{symbol}/{variant}"


@dataclass(frozen=True)
class DataConfig:
    urls: NSEUrls = field(default_factory=NSEUrls)
    history_years: int = 6
    min_history_years: int = 3
    yf_batch_size: int = 75
    request_timeout_s: float = 20.0
    max_retries: int = 4
    backoff_base_s: float = 1.5
    nse_min_interval_s: float = 1.0
    screener_min_interval_s: float = 2.0
    max_missing_bar_pct: float = 0.05
    validation_window: int = 260
    close_mismatch_pct: float = 0.005
    universe_refresh_days: int = 7
    fundamentals_max_age_days: int = 30
    delivery_backfill_days: int = 90
    readiness_deadline_hour_ist: int = 22
    readiness_retry_minutes: int = 15
    yf_index_tickers: dict[str, str] = field(default_factory=lambda: {
        "NIFTY50": "^NSEI",
        "NIFTY500": "^CRSLDX",
        "INDIAVIX": "^INDIAVIX",
        "USDINR": "INR=X",
        "NIFTYBEES": "NIFTYBEES.NS",
    })
    # Diwali Muhurat sessions (about one hour). Excluded from volume/turnover/delivery averages.
    muhurat_dates: tuple[str, ...] = ("2020-11-14", "2021-11-04", "2022-10-24", "2023-11-12",
                                      "2024-11-01", "2025-10-21")
    financial_industries: tuple[str, ...] = ("Financial Services",)


@dataclass(frozen=True)
class CostConfig:
    """Indian delivery-trade cost stack. Verify with your broker; rates change in Union Budgets."""
    brokerage_per_order_inr: float = 0.0
    brokerage_pct: float = 0.0
    stt_pct: float = 0.001
    exchange_txn_pct: float = 0.0000297
    sebi_fee_per_crore: float = 10.0
    stamp_duty_buy_pct: float = 0.00015
    gst_pct: float = 0.18
    dp_charge_per_sell_inr: float = 15.93
    slippage_pct_per_side: float = 0.0010
    slippage_pct_per_side_illiquid: float = 0.0015
    illiquid_turnover_cr: float = 50.0
    stcg_tax_pct: float = 0.20
    as_of: str = "2025-01"


@dataclass(frozen=True)
class GateConfig:
    weights: dict[str, float] = field(default_factory=lambda: {
        "index_trend": 0.25,
        "breadth": 0.20,
        "breakout_follow_through": 0.15,
        "volatility": 0.20,
        "risk_appetite": 0.10,
        "flows_fx": 0.10,
        "pcr": 0.0,
    })
    full_threshold: float = 70.0
    reduced_threshold: float = 40.0
    multipliers: dict[str, float] = field(default_factory=lambda: {
        "FULL": 1.0, "REDUCED": 0.5, "DEFENSIVE": 0.0})
    max_cards: dict[str, int] = field(default_factory=lambda: {
        "FULL": 10, "REDUCED": 5, "DEFENSIVE": 0})
    smoothing_span: int = 3
    upgrade_confirm_days: int = 3
    downgrade_confirm_days: int = 2
    shock_index_drop: float = -0.03
    shock_vix_jump: float = 0.20
    # index_trend points
    trend_points: dict[str, float] = field(default_factory=lambda: {
        "above_50": 25, "above_200": 25, "dma50_gt_200": 20, "slope200": 15, "slope50": 15})
    # breadth
    breadth_200_lo: float = 25.0
    breadth_200_hi: float = 75.0
    breadth_50_lo: float = 20.0
    breadth_50_hi: float = 80.0
    nhnl_lo: float = -5.0
    nhnl_hi: float = 5.0
    breadth_mix: tuple[float, float, float] = (0.5, 0.3, 0.2)
    divergence_flag_pp: float = 15.0
    # follow-through
    ft_lookback_high: int = 50
    ft_horizon: int = 5
    ft_window: int = 20
    ft_min_events: int = 15
    ft_lo: float = 0.35
    ft_hi: float = 0.65
    # volatility
    vix_pct_window: int = 252
    vix_low: float = 13.0
    vix_high: float = 22.0
    vix_extreme: float = 28.0
    vix_adj: tuple[float, float, float] = (5.0, -10.0, -20.0)
    vix_ema_fast: int = 5
    vix_ema_slow: int = 20
    vix_ratio_good: float = 0.90
    vix_ratio_bad: float = 1.15
    vix_roc_window: int = 20
    vol_mix: tuple[float, float] = (0.6, 0.4)
    # risk appetite / flows
    z_window: int = 252
    z_min_periods: int = 60
    z_scale: float = 15.0
    fii_window: int = 10
    fii_min_history: int = 60
    fx_roc_window: int = 20
    # pcr (info only)
    pcr_best: tuple[float, float] = (1.0, 1.3)
    pcr_bad: tuple[float, float] = (0.7, 1.6)
    event_lookahead_sessions: int = 2
    event_multiplier_cap: float = 0.5
    # account drawdown governor
    dd_half_risk: float = 0.08
    dd_stop_new: float = 0.15
    losing_streak_half: int = 4


@dataclass(frozen=True)
class ScannerConfig:
    min_price: float = 50.0
    min_bars: int = 260
    min_median_turnover_cr: float = 25.0
    turnover_window: int = 20
    exclude_bands: tuple[str, ...] = ("2", "5")
    max_locked_days: int = 2
    locked_window: int = 20
    ema200_slope_window: int = 20
    min_close_to_52wh: float = 0.75
    min_delivery_pct: float = 35.0
    delivery_median_window: int = 60
    results_blackout_sessions: int = 5
    results_blackout_enabled: bool = True
    anomaly_move_pct: float = 0.25
    anomaly_window: int = 60
    extended_ema20_pct: float = 0.10
    extended_5d_ret: float = 0.15
    min_universe_for_percentiles: int = 30
    allowed_series: tuple[str, ...] = ("EQ",)
    weights: dict[str, float] = field(default_factory=lambda: {
        "relative_strength": 0.30,
        "accumulation": 0.25,
        "trend_contraction": 0.25,
        "high_proximity": 0.20,
    })
    rs_horizons: tuple[tuple[int, float], ...] = ((21, 0.4), (63, 0.4), (126, 0.2))
    rs_stock_industry_mix: tuple[float, float] = (0.75, 0.25)
    accum_mix: dict[str, float] = field(default_factory=lambda: {
        "updown_volume": 0.35, "delivery_updown": 0.35, "delivery_ratio": 0.15, "clv": 0.15})
    distribution_drop: float = -0.01
    distribution_window: int = 25
    distribution_free: int = 3
    distribution_penalty: float = 5.0
    prox_full: float = 0.90
    prox_zero: float = 0.75
    new_high_volume_mult: float = 1.5
    top_n_for_analysis: int = 20
    rs_leaders_n: int = 15


@dataclass(frozen=True)
class SetupConfig:
    pivot_lookback: int = 15
    base_lookback: int = 40
    max_base_depth: float = 0.25
    tight_lookback: int = 7
    tight_atr_mult: float = 2.0
    near_pivot_pct: float = 0.03
    trigger_buffer_atr: float = 0.1
    stop_buffer_atr: float = 0.1
    breakout_validity: int = 3
    breakout_volume_mult: float = 1.5
    breakout_close_position: float = 0.7
    chase_limit_atr: float = 0.5
    pullback_ema_tolerance_atr: float = 0.5
    pullback_min_to_52wh: float = 0.85
    pullback_stop_lookback: int = 5
    pullback_validity: int = 2
    grade_a_min_score: float = 80.0
    grade_a_min_rs_pct: float = 80.0


@dataclass(frozen=True)
class RiskConfig:
    min_stop_atr: float = 1.0
    max_stop_atr: float = 2.5
    max_stop_pct: float = 0.08
    t1_r: float = 2.0
    t2_r: float = 3.0
    t1_exit_fraction: float = 0.5
    fast_trail_r: float = 3.0
    time_stop_sessions: int = 15
    time_stop_min_r: float = 1.0
    min_net_rr_t1: float = 1.5
    gap_skip_atr: float = 0.5
    sl_limit_buffer_pct: float = 0.003


@dataclass(frozen=True)
class VetoConfig:
    max_pledge_pct: float = 20.0
    max_pledge_increase_pp: float = 5.0
    max_promoter_drop_pp: float = 3.0
    min_cfo_pat_3y: float = 0.5
    max_receivable_excess_pp: float = 20.0
    max_debt_equity: float = 1.5
    debt_equity_exempt_industries: tuple[str, ...] = ("Power", "Construction", "Realty")
    min_interest_coverage: float = 2.0
    max_other_income_pbt: float = 0.40
    min_car_pct: float = 15.0
    borderline_fraction: float = 0.10
    red_flag_keywords: tuple[str, ...] = (
        "auditor resign", "resignation of statutory auditor", "rating downgrade", "downgrade",
        "sebi order", "show cause", "forensic audit", "pledge", "default", "insolvency",
    )
    hard_veto_keywords: tuple[str, ...] = (
        "auditor resign", "resignation of statutory auditor", "forensic audit", "insolvency",
    )


@dataclass(frozen=True)
class BacktestConfig:
    gate_switch_cost_pct: float = 0.001
    cash_yield_annual: float = 0.065
    oos_months: int = 12
    random_seeds: int = 20
    sensitivity_threshold_shift: float = 5.0
    sensitivity_weight_scale: float = 0.20
    zone_concentration_warn: float = 0.80
    trading_days_per_year: int = 252
    use_gate: bool = True


@dataclass(frozen=True)
class Settings:
    paths: Paths = field(default_factory=Paths)
    account: AccountConfig = field(default_factory=AccountConfig)
    claude: ClaudeConfig = field(default_factory=ClaudeConfig)
    data: DataConfig = field(default_factory=DataConfig)
    costs: CostConfig = field(default_factory=CostConfig)
    gate: GateConfig = field(default_factory=GateConfig)
    scanner: ScannerConfig = field(default_factory=ScannerConfig)
    setups: SetupConfig = field(default_factory=SetupConfig)
    risk: RiskConfig = field(default_factory=RiskConfig)
    vetoes: VetoConfig = field(default_factory=VetoConfig)
    backtest: BacktestConfig = field(default_factory=BacktestConfig)
    demo: bool = False

    def with_account(self, **kwargs: float) -> "Settings":
        return replace(self, account=replace(self.account, **kwargs))

    @property
    def db_path(self) -> Path:
        return self.paths.demo_db if self.demo else self.paths.db


def _env_float(name: str, default: float) -> float:
    raw = os.getenv(name)
    if raw is None or raw.strip() == "":
        return default
    try:
        return float(raw)
    except ValueError:
        return default


def load_settings(demo: bool = False, env_file: Path | None = None) -> Settings:
    """Build Settings from defaults plus `.env` overrides."""
    load_dotenv(env_file or PROJECT_ROOT / ".env", override=False)
    base = AccountConfig()
    account = AccountConfig(
        capital_inr=_env_float("ACCOUNT_CAPITAL_INR", base.capital_inr),
        risk_per_trade_pct=_env_float("RISK_PER_TRADE_PCT", base.risk_per_trade_pct),
        max_position_pct=_env_float("MAX_POSITION_PCT", base.max_position_pct),
        max_open_risk_pct=_env_float("MAX_OPEN_RISK_PCT", base.max_open_risk_pct),
        max_per_sector=int(_env_float("MAX_PER_SECTOR", base.max_per_sector)),
        max_adtv_participation_pct=_env_float("MAX_ADTV_PARTICIPATION_PCT",
                                              base.max_adtv_participation_pct),
    )
    claude = replace(ClaudeConfig(), api_key=os.getenv("ANTHROPIC_API_KEY") or None,
                     model=os.getenv("CLAUDE_MODEL") or ClaudeConfig().model)
    return Settings(account=account, claude=claude, demo=demo)
