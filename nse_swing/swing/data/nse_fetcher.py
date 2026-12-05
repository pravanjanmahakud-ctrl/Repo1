"""NSE fetchers. Every network function has a pure `parse_*` partner that is unit-tested
against fixtures, so format changes are caught without the network.

Formats:
- `sec_bhavdata_full_DDMMYYYY.csv`: price + DELIV_QTY/DELIV_PER (primary for both).
- UDiFF `BhavCopy_NSE_CM_..._F_0000.csv.zip`: price only (no delivery!). Fallback for price.
- `MTO_DDMMYYYY.DAT`: security-wise delivery position. Fallback for delivery.
"""
from __future__ import annotations

import io
import logging
import zipfile
from datetime import date
from typing import Any, Iterable

import pandas as pd

from swing.config import DataConfig
from swing.data.http import FetchError, RateLimitedSession

log = logging.getLogger(__name__)


def _num(s: pd.Series) -> pd.Series:
    return pd.to_numeric(s.astype(str).str.replace(",", "").str.strip()
                         .replace({"-": None, "": None, "nan": None}), errors="coerce")


# ------------------------------------------------------------------ parsers (pure)
def parse_nifty500_list(text: str, list_date: str) -> pd.DataFrame:
    df = pd.read_csv(io.StringIO(text))
    df.columns = [c.strip() for c in df.columns]
    out = pd.DataFrame({
        "symbol": df["Symbol"].astype(str).str.strip(),
        "company": df.get("Company Name", df["Symbol"]).astype(str).str.strip(),
        "industry": df.get("Industry", pd.Series(["Unknown"] * len(df))).astype(str).str.strip(),
        "isin": df.get("ISIN Code", pd.Series([""] * len(df))).astype(str).str.strip(),
    })
    out["list_date"] = list_date
    return out[out["symbol"] != ""].drop_duplicates("symbol")


def parse_sec_bhavdata_full(text: str) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Return (bhavcopy, delivery) frames from sec_bhavdata_full."""
    df = pd.read_csv(io.StringIO(text), skipinitialspace=True)
    df.columns = [c.strip().upper() for c in df.columns]
    for c in ("SYMBOL", "SERIES", "DATE1"):
        df[c] = df[c].astype(str).str.strip()
    d = pd.to_datetime(df["DATE1"], format="%d-%b-%Y", errors="coerce").dt.strftime("%Y-%m-%d")
    bhav = pd.DataFrame({
        "symbol": df["SYMBOL"], "series": df["SERIES"], "date": d,
        "open": _num(df["OPEN_PRICE"]), "high": _num(df["HIGH_PRICE"]),
        "low": _num(df["LOW_PRICE"]), "close": _num(df["CLOSE_PRICE"]),
        "prev_close": _num(df["PREV_CLOSE"]), "volume": _num(df["TTL_TRD_QNTY"]),
        "turnover_inr": _num(df["TURNOVER_LACS"]) * 1e5,
    })
    deliv = pd.DataFrame({
        "symbol": df["SYMBOL"], "date": d, "traded_qty": _num(df["TTL_TRD_QNTY"]),
        "deliv_qty": _num(df["DELIV_QTY"]), "deliv_pct": _num(df["DELIV_PER"]),
        "series": df["SERIES"],
    })
    deliv = deliv[deliv["series"] == "EQ"].drop(columns="series").dropna(subset=["deliv_qty"])
    return bhav.dropna(subset=["close"]), deliv


def parse_udiff_bhavcopy(raw: bytes) -> pd.DataFrame:
    """Parse UDiFF CM bhavcopy (zip or plain csv bytes). No delivery data in this format."""
    if raw[:2] == b"PK":
        with zipfile.ZipFile(io.BytesIO(raw)) as zf:
            raw = zf.read(zf.namelist()[0])
    df = pd.read_csv(io.BytesIO(raw))
    df.columns = [c.strip() for c in df.columns]
    return pd.DataFrame({
        "symbol": df["TckrSymb"].astype(str).str.strip(),
        "series": df["SctySrs"].astype(str).str.strip(),
        "date": pd.to_datetime(df["TradDt"]).dt.strftime("%Y-%m-%d"),
        "open": _num(df["OpnPric"]), "high": _num(df["HghPric"]), "low": _num(df["LwPric"]),
        "close": _num(df["ClsPric"]), "prev_close": _num(df["PrvsClsgPric"]),
        "volume": _num(df["TtlTradgVol"]), "turnover_inr": _num(df["TtlTrfVal"]),
    }).dropna(subset=["close"])


def parse_mto(text: str, d: date) -> pd.DataFrame:
    """MTO .DAT: records of type 20 = `20,<sr>,SYMBOL,SERIES,traded,deliverable,pct`."""
    rows = []
    for line in text.splitlines():
        parts = [p.strip() for p in line.split(",")]
        if len(parts) >= 7 and parts[0] == "20" and parts[3] == "EQ":
            try:
                rows.append((parts[2], d.isoformat(), float(parts[4]), float(parts[5]), float(parts[6])))
            except ValueError:
                continue
    return pd.DataFrame(rows, columns=["symbol", "date", "traded_qty", "deliv_qty", "deliv_pct"])


def parse_fii_dii(payload: Any) -> pd.DataFrame:
    """fiidiiTradeReact: list of {category, date, buyValue, sellValue, netValue} (₹ Cr)."""
    rows: dict[str, dict[str, float]] = {}
    for item in payload or []:
        cat = str(item.get("category", "")).upper()
        try:
            d = pd.to_datetime(item.get("date"), format="%d-%b-%Y").strftime("%Y-%m-%d")
            net = float(str(item.get("netValue")).replace(",", ""))
        except (ValueError, TypeError):
            continue
        key = "fii_net" if ("FII" in cat or "FPI" in cat) else "dii_net" if "DII" in cat else None
        if key:
            rows.setdefault(d, {})[key] = net
    return pd.DataFrame([{"date": d, "fii_net": v.get("fii_net"), "dii_net": v.get("dii_net")}
                         for d, v in rows.items()])


def collect_symbols(payload: Any) -> set[str]:
    """Walk any JSON shape and collect values under a 'symbol' key (ASM/GSM/ESM formats vary)."""
    found: set[str] = set()

    def walk(x: Any) -> None:
        if isinstance(x, dict):
            for k, v in x.items():
                if k.lower() in ("symbol", "sym") and isinstance(v, str) and v.strip():
                    found.add(v.strip().upper())
                else:
                    walk(v)
        elif isinstance(x, list):
            for v in x:
                walk(v)

    walk(payload)
    return found


def parse_price_bands(text: str, d: str) -> pd.DataFrame:
    df = pd.read_csv(io.StringIO(text), skipinitialspace=True)
    df.columns = [c.strip().lower() for c in df.columns]
    band = df["band"].astype(str).str.strip().str.replace(".0", "", regex=False)
    return pd.DataFrame({"date": d, "symbol": df["symbol"].astype(str).str.strip(),
                         "series": df["series"].astype(str).str.strip(), "band": band})


def parse_holidays(payload: Any) -> pd.DataFrame:
    rows = []
    for item in (payload or {}).get("CM", []):
        try:
            d = pd.to_datetime(item["tradingDate"], format="%d-%b-%Y").strftime("%Y-%m-%d")
        except (KeyError, ValueError):
            continue
        rows.append((d, item.get("description", "")))
    return pd.DataFrame(rows, columns=["date", "description"])


def parse_corp_actions(payload: Any) -> pd.DataFrame:
    rows = []
    for item in payload or []:
        try:
            d = pd.to_datetime(item["exDate"], format="%d-%b-%Y").strftime("%Y-%m-%d")
        except (KeyError, ValueError):
            continue
        rows.append((str(item.get("symbol", "")).strip(), d, str(item.get("subject", "")).strip()))
    return pd.DataFrame(rows, columns=["symbol", "ex_date", "purpose"])


def parse_board_meetings(payload: Any) -> pd.DataFrame:
    rows = []
    for item in payload or []:
        try:
            d = pd.to_datetime(item["bm_date"], format="%d-%b-%Y").strftime("%Y-%m-%d")
        except (KeyError, ValueError):
            continue
        rows.append((str(item.get("bm_symbol", "")).strip(), d,
                     str(item.get("bm_purpose", "")).strip()))
    return pd.DataFrame(rows, columns=["symbol", "date", "purpose"])


def parse_announcements(payload: Any) -> list[str]:
    out = []
    for item in payload or []:
        subj = " - ".join(str(item.get(k, "")).strip() for k in ("desc", "attchmntText")
                          if item.get(k))
        if subj:
            out.append(subj[:300])
    return out


def parse_preopen(payload: Any) -> pd.DataFrame:
    rows = []
    for item in (payload or {}).get("data", []):
        md = item.get("metadata", {})
        try:
            rows.append((md["symbol"], float(md.get("iep") or md.get("finalPrice") or md["lastPrice"])))
        except (KeyError, TypeError, ValueError):
            continue
    return pd.DataFrame(rows, columns=["symbol", "preopen_price"])


def parse_option_chain_pcr(payload: Any) -> float | None:
    """Total PE OI / total CE OI across the returned strikes (nearest expiries)."""
    try:
        data = payload["records"]["data"]
    except (KeyError, TypeError):
        return None
    ce = sum(float(r["CE"]["openInterest"]) for r in data if "CE" in r)
    pe = sum(float(r["PE"]["openInterest"]) for r in data if "PE" in r)
    return pe / ce if ce > 0 else None


# ------------------------------------------------------------------ fetchers
class NSEFetcher:
    """Network access to NSE. Raises FetchError; callers degrade gracefully."""

    def __init__(self, cfg: DataConfig):
        self.cfg = cfg
        self.http = RateLimitedSession(cfg.nse_min_interval_s, cfg.request_timeout_s,
                                       cfg.max_retries, cfg.backoff_base_s,
                                       warmup_url=cfg.urls.home)

    def nifty500(self, list_date: str) -> pd.DataFrame:
        last: Exception | None = None
        for url in self.cfg.urls.nifty500_list:
            try:
                return parse_nifty500_list(self.http.get(url).text, list_date)
            except Exception as exc:  # noqa: BLE001 - try next mirror
                last = exc
        raise FetchError(f"Nifty 500 list unavailable: {last}")

    def bhav_and_delivery(self, d: date) -> tuple[pd.DataFrame, pd.DataFrame, str]:
        """Prices + delivery for one session. Returns (bhav, delivery, source)."""
        try:
            text = self.http.get(self.cfg.urls.sec_bhavdata_full.format(ddmmyyyy=d.strftime("%d%m%Y"))).text
            bhav, deliv = parse_sec_bhavdata_full(text)
            return bhav, deliv, "sec_bhavdata_full"
        except Exception as exc:  # noqa: BLE001
            log.warning("sec_bhavdata_full %s unavailable (%s); trying UDiFF + MTO", d, exc)
        bhav = parse_udiff_bhavcopy(self.http.get(
            self.cfg.urls.udiff_bhavcopy.format(yyyymmdd=d.strftime("%Y%m%d"))).content)
        try:
            deliv = parse_mto(self.http.get(self.cfg.urls.mto.format(ddmmyyyy=d.strftime("%d%m%Y"))).text, d)
        except Exception as exc:  # noqa: BLE001
            log.warning("MTO delivery %s unavailable: %s", d, exc)
            deliv = pd.DataFrame(columns=["symbol", "date", "traded_qty", "deliv_qty", "deliv_pct"])
        return bhav, deliv, "udiff+mto"

    def fii_dii(self) -> pd.DataFrame:
        return parse_fii_dii(self.http.get_json(self.cfg.urls.fii_dii))

    def surveillance(self, d: str) -> pd.DataFrame:
        rows = []
        for name, url in (("ASM", self.cfg.urls.asm), ("GSM", self.cfg.urls.gsm),
                          ("ESM", self.cfg.urls.esm)):
            try:
                for s in collect_symbols(self.http.get_json(url)):
                    rows.append((d, s, name))
            except Exception as exc:  # noqa: BLE001
                log.warning("%s list unavailable: %s", name, exc)
                if name in ("ASM", "GSM"):
                    raise FetchError(f"{name} list unavailable") from exc
        return pd.DataFrame(rows, columns=["date", "symbol", "list_name"])

    def price_bands(self, d: str) -> pd.DataFrame:
        return parse_price_bands(self.http.get(self.cfg.urls.price_bands).text, d)

    def holidays(self) -> pd.DataFrame:
        return parse_holidays(self.http.get_json(self.cfg.urls.holidays))

    def corp_actions(self, frm: date, to: date) -> pd.DataFrame:
        return parse_corp_actions(self.http.get_json(self.cfg.urls.corp_actions.format(
            frm=frm.strftime("%d-%m-%Y"), to=to.strftime("%d-%m-%Y"))))

    def board_meetings(self, frm: date, to: date) -> pd.DataFrame:
        return parse_board_meetings(self.http.get_json(self.cfg.urls.board_meetings.format(
            frm=frm.strftime("%d-%m-%Y"), to=to.strftime("%d-%m-%Y"))))

    def announcements(self, symbol: str, frm: date, to: date) -> list[str]:
        return parse_announcements(self.http.get_json(self.cfg.urls.announcements.format(
            symbol=symbol, frm=frm.strftime("%d-%m-%Y"), to=to.strftime("%d-%m-%Y"))))

    def preopen(self) -> pd.DataFrame:
        return parse_preopen(self.http.get_json(self.cfg.urls.preopen))

    def nifty_pcr(self) -> float | None:
        for url in self.cfg.urls.option_chain:
            try:
                pcr = parse_option_chain_pcr(self.http.get_json(url))
                if pcr:
                    return pcr
            except Exception as exc:  # noqa: BLE001
                log.warning("Option chain unavailable: %s", exc)
        return None


def symbols_in(df: pd.DataFrame, symbols: Iterable[str]) -> pd.DataFrame:
    s = set(symbols)
    return df[df["symbol"].isin(s)]
