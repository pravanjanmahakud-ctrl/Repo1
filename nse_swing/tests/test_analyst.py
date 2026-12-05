from __future__ import annotations

import json
from types import SimpleNamespace

import pytest

from swing.analyst.blender import blend, quality_multiplier
from swing.analyst.claude_client import JSON_SCHEMA, SCORE_KEYS, ClaudeAnalyst, ReviewResult, Review
from swing.analyst.metrics import compute_metrics, metrics_hash, missing_fraction
from swing.analyst.vetoes import VetoFinding, evaluate_vetoes, is_vetoed
from swing.config import ClaudeConfig, VetoConfig
from swing.data.fundamentals_fetcher import parse_screener
from swing.data.storage import Storage
from tests.conftest import FIXTURES

V = VetoConfig()


@pytest.fixture(scope="module")
def metrics():
    return compute_metrics(parse_screener((FIXTURES / "screener_sample.html").read_text()), False)


def test_metrics_deterministic(metrics):
    m = metrics
    assert m["quarter_end"] == "Dec 2025"
    assert m["sales_growth_yoy_pct"] == pytest.approx((140 - 110) / 110 * 100, rel=1e-3)  # Dec25 vs Dec24
    assert m["sales_growth_qoq_pct"] == pytest.approx((140 - 130) / 130 * 100, rel=1e-3)
    assert m["pat_growth_yoy_pct"] == pytest.approx((16 - 11) / 11 * 100, rel=1e-3)
    assert m["cfo_pat_3y"] == pytest.approx(135 / 128, abs=0.01)
    assert m["debt_equity"] == pytest.approx(48 / 240, abs=0.01)
    assert m["interest_coverage"] == pytest.approx((64 + 4) / 4, abs=0.01)
    assert m["other_income_to_pbt"] == pytest.approx(4 / 64, abs=0.01)
    assert m["promoter_change_qoq_pp"] == pytest.approx(-0.5)
    assert m["roce_pct"] == 23
    assert m["pledge_pct"] is None                      # never guessed
    assert metrics_hash(m) == metrics_hash(dict(m))
    assert 0 <= missing_fraction(m) < 0.3


def test_financial_metrics_skip_nonfin_fields():
    m = compute_metrics(parse_screener((FIXTURES / "screener_sample.html").read_text()), True)
    assert m["segment"] == "FINANCIAL" and "cfo_pat_3y" not in m and "debt_equity" not in m


def test_vetoes(metrics):
    f = evaluate_vetoes(metrics, V, "Capital Goods")
    assert not is_vetoed(f)
    assert any(x.rule == "pledge" and x.severity == "INFO" for x in f)   # missing pledge shown
    bad = dict(metrics, pledge_pct=35.0, cfo_pat_3y=0.3, debt_equity=2.5)
    rules = {x.rule for x in evaluate_vetoes(bad, V, "Capital Goods") if x.severity == "VETO"}
    assert {"pledge", "cash_conversion", "leverage"} <= rules
    assert "leverage" not in {x.rule for x in evaluate_vetoes(bad, V, "Power") if x.severity == "VETO"}
    border = dict(metrics, pledge_pct=19.0)
    assert any(x.severity == "WARN" and x.rule == "pledge" for x in evaluate_vetoes(border, V))
    ann = evaluate_vetoes(metrics, V, announcements=["Resignation of Statutory Auditor of the company"])
    assert is_vetoed(ann)


def test_unavailable_fundamentals_warn_not_veto():
    f = evaluate_vetoes({"available": False}, V)
    assert not is_vetoed(f) and f[0].severity == "WARN"


def _review(q=7, disq=()):
    return Review(verdict="PASS", scores={k: q for k in SCORE_KEYS},
                  disqualifiers=[{"issue": d, "metric": "x"} for d in disq], positives=[], missing_metrics=[],
                  rationale="ok")


def test_quality_multiplier_bounds():
    assert quality_multiplier(1) == pytest.approx(0.9)
    assert quality_multiplier(10) == pytest.approx(1.1)
    assert quality_multiplier(None) == 1.0


def test_blend_ranks_and_vetoes():
    rows = [("A", 80.0, [], ReviewResult("A", "OK", _review(2))),
            ("B", 78.0, [], ReviewResult("B", "OK", _review(10))),
            ("C", 90.0, [VetoFinding("pledge", "VETO", "pledge")], ReviewResult("C", "OK", _review(9)))]
    out = {r.symbol: r for r in blend(rows)}
    assert out["B"].final_score > out["A"].final_score
    assert out["B"].rank_delta > 0 and out["A"].rank_delta < 0
    assert out["C"].vetoed
    assert blend(rows)[-1].symbol == "C"


class FakeMessages:
    def __init__(self, texts, stop="end_turn"):
        self.texts = list(texts)
        self.calls = 0
        self.stop = stop

    def create(self, **kw):
        self.calls += 1
        assert kw["output_config"]["format"]["schema"] == JSON_SCHEMA
        assert "temperature" not in kw
        t = self.texts.pop(0)
        return SimpleNamespace(content=[SimpleNamespace(type="text", text=t)], stop_reason=self.stop,
                               usage=SimpleNamespace(input_tokens=1000, output_tokens=200))


class FakeClient:
    def __init__(self, texts, stop="end_turn"):
        self.messages = FakeMessages(texts, stop)
        self.beta = SimpleNamespace(messages=self.messages)


VALID = _review(8).model_dump_json()


def _analyst(tmp_path, texts, stop="end_turn"):
    cfg = ClaudeConfig(api_key="test")
    client = FakeClient(texts, stop)
    return ClaudeAnalyst(cfg, Storage(tmp_path / "c.db"), client), client


def test_claude_valid_then_cached(tmp_path, metrics):
    a, client = _analyst(tmp_path, [VALID])
    r1 = a.review("ABC", "IT", metrics, metrics_hash(metrics), [], {})
    assert r1.status == "OK" and r1.review.quality == 8 and r1.cost_usd > 0
    r2 = a.review("ABC", "IT", metrics, metrics_hash(metrics), [], {})
    assert r2.status == "CACHED" and client.messages.calls == 1


def test_claude_retry_once_then_success(tmp_path, metrics):
    a, client = _analyst(tmp_path, ["not json", VALID])
    r = a.review("ABC", "IT", metrics, "h", [], {})
    assert r.status == "OK" and client.messages.calls == 2


def test_claude_two_failures_mark_unavailable(tmp_path, metrics):
    bad = json.dumps({"verdict": "PASS", "scores": {k: 99 for k in SCORE_KEYS}, "disqualifiers": [],
                      "positives": [], "missing_metrics": [], "rationale": "x"})
    a, client = _analyst(tmp_path, [bad, "{}"])
    r = a.review("ABC", "IT", metrics, "h", [], {})
    assert r.status == "AI_UNAVAILABLE" and client.messages.calls == 2 and r.review is None


def test_claude_refusal_is_unavailable(tmp_path, metrics):
    a, _ = _analyst(tmp_path, [VALID, VALID], stop="refusal")
    assert a.review("ABC", "IT", metrics, "h", [], {}).status == "AI_UNAVAILABLE"


def test_no_key_means_unavailable(tmp_path, metrics):
    a = ClaudeAnalyst(ClaudeConfig(api_key=None), Storage(tmp_path / "c.db"))
    assert a.review("ABC", "IT", metrics, "h", [], {}).status == "AI_UNAVAILABLE"
