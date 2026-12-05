from __future__ import annotations

import io
import zipfile
from datetime import date

import pytest

from swing.data.fundamentals_fetcher import parse_screener
from swing.data.nse_fetcher import (collect_symbols, parse_board_meetings, parse_corp_actions,
                                    parse_fii_dii, parse_holidays, parse_mto, parse_nifty500_list,
                                    parse_option_chain_pcr, parse_preopen, parse_price_bands,
                                    parse_sec_bhavdata_full, parse_udiff_bhavcopy)
from tests.conftest import FIXTURES


def test_sec_bhavdata_full_prices_and_delivery():
    bhav, deliv = parse_sec_bhavdata_full((FIXTURES / "sec_bhavdata_full_04122026.csv").read_text())
    r = bhav.set_index("symbol").loc["RELIANCE"]
    assert r["date"] == "2026-12-04" and r["close"] == 1517.40 and r["series"] == "EQ"
    assert r["turnover_inr"] == pytest.approx(15102.20 * 1e5)
    assert set(deliv["symbol"]) == {"RELIANCE", "TCS"}          # EQ only, '-' dropped
    assert deliv.set_index("symbol").loc["TCS", "deliv_pct"] == 60.0
    assert bhav.set_index("symbol").loc["SMALLCO", "series"] == "BE"


def test_udiff_zip_has_no_delivery_but_parses_prices():
    csv = ("TradDt,BizDt,Sgmt,Src,FinInstrmTp,FinInstrmId,ISIN,TckrSymb,SctySrs,OpnPric,HghPric,LwPric,"
           "ClsPric,LastPric,PrvsClsgPric,TtlTradgVol,TtlTrfVal\n"
           "2026-12-04,2026-12-04,CM,NSE,STK,2885,INE002A01018,RELIANCE,EQ,1502,1520.5,1495.1,1517.4,"
           "1518,1500,1000000,1510220000\n")
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        zf.writestr("BhavCopy.csv", csv)
    df = parse_udiff_bhavcopy(buf.getvalue())
    assert df.iloc[0]["symbol"] == "RELIANCE" and df.iloc[0]["close"] == 1517.4
    assert "deliv_qty" not in df.columns
    assert parse_udiff_bhavcopy(csv.encode()).iloc[0]["turnover_inr"] == 1510220000


def test_mto_delivery_eq_only():
    df = parse_mto((FIXTURES / "MTO_04122026.DAT").read_text(), date(2026, 12, 4))
    assert list(df["symbol"]) == ["RELIANCE", "TCS"]
    assert df.iloc[0]["deliv_qty"] == 550000


def test_nifty500_list():
    df = parse_nifty500_list((FIXTURES / "ind_nifty500list.csv").read_text(), "2026-12-04")
    assert len(df) == 3
    assert df.set_index("symbol").loc["HDFCBANK", "industry"] == "Financial Services"


def test_price_bands():
    df = parse_price_bands((FIXTURES / "sec_list.csv").read_text(), "2026-12-04")
    b = df.set_index("symbol")["band"]
    assert b["SMALLCO"] == "5" and b["RELIANCE"] == "No Band" and b["MIDCO"] == "20"


def test_fii_dii():
    payload = [{"category": "DII **", "date": "04-Dec-2026", "buyValue": "1", "sellValue": "1", "netValue": "1,234.5"},
               {"category": "FII/FPI *", "date": "04-Dec-2026", "buyValue": "1", "sellValue": "1", "netValue": "-987.6"},
               {"category": "FII/FPI *", "date": "bad", "netValue": "x"}]
    df = parse_fii_dii(payload)
    assert len(df) == 1
    assert df.iloc[0]["fii_net"] == -987.6 and df.iloc[0]["dii_net"] == 1234.5


def test_collect_symbols_any_shape():
    payload = {"longterm": {"data": [{"symbol": "AAA", "x": 1}]}, "shortterm": {"data": [{"symbol": "bbb"}]},
               "other": [[{"sym": "CCC"}]]}
    assert collect_symbols(payload) == {"AAA", "BBB", "CCC"}


def test_holidays_corp_actions_board_meetings_preopen():
    assert parse_holidays({"CM": [{"tradingDate": "26-Jan-2027", "description": "Republic Day"}]}).iloc[0]["date"] == "2027-01-26"
    ca = parse_corp_actions([{"symbol": "ABC", "subject": "Dividend - Rs 10 Per Share", "exDate": "10-Dec-2026"},
                             {"symbol": "BAD", "exDate": "-"}])
    assert len(ca) == 1 and ca.iloc[0]["ex_date"] == "2026-12-10"
    bm = parse_board_meetings([{"bm_symbol": "ABC", "bm_date": "08-Dec-2026", "bm_purpose": "Financial Results"}])
    assert bm.iloc[0]["purpose"] == "Financial Results"
    po = parse_preopen({"data": [{"metadata": {"symbol": "ABC", "iep": 101.5}}, {"metadata": {}}]})
    assert po.iloc[0]["preopen_price"] == 101.5 and len(po) == 1


def test_option_chain_pcr():
    payload = {"records": {"data": [{"CE": {"openInterest": 100}, "PE": {"openInterest": 120}},
                                    {"PE": {"openInterest": 30}}]}}
    assert parse_option_chain_pcr(payload) == pytest.approx(1.5)
    assert parse_option_chain_pcr({"bad": 1}) is None


def test_screener_parse():
    p = parse_screener((FIXTURES / "screener_sample.html").read_text())
    assert p["quarters"]["periods"][-1] == "Dec 2025"
    assert p["quarters"]["rows"]["Sales"][-1] == 140
    assert p["quarters"]["rows"]["OPM %"][0] == 15
    assert p["top_ratios"]["ROCE"] == 22.5
    assert p["shareholding"]["rows"]["Promoters"] == [55.0, 55.0, 54.5]
