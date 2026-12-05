"""Blend L2 scores with the fundamental review.

final = L2 * (0.9 + 0.2 * (q - 1) / 9), q = mean Claude score (1-10): at most a +/-10% tilt.
AI cannot rescue a vetoed stock and cannot create a trade card for a stock without a setup.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from swing.analyst.claude_client import ReviewResult
from swing.analyst.vetoes import VetoFinding, is_vetoed


def quality_multiplier(q: float | None) -> float:
    if q is None:
        return 1.0
    q = min(10.0, max(1.0, q))
    return 0.9 + 0.2 * (q - 1.0) / 9.0


@dataclass
class BlendRow:
    symbol: str
    l2_score: float
    final_score: float
    quality: float | None
    ai_status: str
    vetoed: bool
    findings: list[VetoFinding] = field(default_factory=list)
    ai_disqualifiers: list[dict[str, str]] = field(default_factory=list)
    rationale: str = ""
    l2_rank: int = 0
    final_rank: int = 0
    rank_delta: int = 0
    review_json: dict[str, Any] | None = None


def blend(rows: list[tuple[str, float, list[VetoFinding], ReviewResult | None]]) -> list[BlendRow]:
    out: list[BlendRow] = []
    for sym, l2, findings, rr in rows:
        q = rr.review.quality if rr and rr.review else None
        verdict_ok = rr and rr.review and rr.review.verdict != "INSUFFICIENT_DATA"
        mult = quality_multiplier(q if verdict_ok else None)
        out.append(BlendRow(
            symbol=sym, l2_score=round(l2, 2), final_score=round(l2 * mult, 2), quality=None if q is None else round(q, 2),
            ai_status=rr.status if rr else "SKIPPED", vetoed=is_vetoed(findings), findings=findings,
            ai_disqualifiers=[d.model_dump() for d in rr.review.disqualifiers] if rr and rr.review else [],
            rationale=rr.review.rationale if rr and rr.review else (rr.error if rr else ""),
            review_json=rr.review.model_dump() if rr and rr.review else None))
    for i, r in enumerate(sorted(out, key=lambda x: -x.l2_score), 1):
        r.l2_rank = i
    for i, r in enumerate(sorted(out, key=lambda x: -x.final_score), 1):
        r.final_rank = i
        r.rank_delta = r.l2_rank - r.final_rank       # positive = moved up
    return sorted(out, key=lambda x: (x.vetoed, -x.final_score))
