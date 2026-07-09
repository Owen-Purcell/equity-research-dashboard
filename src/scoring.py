"""
Weighted BUY / HOLD / SELL scoring.

Every sub-score is normalized to the range [-100, +100], where +100 is
maximally bullish and -100 is maximally bearish. The four sub-scores are
then combined with fixed weights:

    DCF fair value gap   40%   <- the model's single best estimate of intrinsic
                                  value, so it gets the largest single weight.
    Relative valuation   20%   <- sanity check against sector peers in case the
                                  DCF's own assumptions (growth/WACC) are off;
                                  catches "cheap for a reason" / "priced for
                                  perfection" situations the DCF alone misses.
    Fundamental quality  20%   <- profitability (ROE/ROIC/margins) and balance
                                  sheet health (leverage/liquidity). A stock
                                  can look statistically cheap and still be a
                                  value trap if the underlying business is
                                  deteriorating or over-levered.
    Momentum/technicals  20%   <- price trend, RSI, and 52-week positioning.
                                  Traders care about entry timing even when
                                  the long-term thesis is sound; this bucket
                                  keeps a screaming "cheap" stock in a
                                  confirmed downtrend from scoring as a
                                  blind BUY.

total_score = 0.40*dcf + 0.20*valuation + 0.20*quality + 0.20*momentum

Verdict thresholds: total_score >= +20 -> BUY, <= -20 -> SELL, else HOLD.
These are deliberately not symmetric around 0 with a wide dead zone (-20 to
+20) so a merely "slightly above average" name reads as HOLD rather than a
false-conviction BUY/SELL.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Optional

from src.dcf import DCFResult
from src.metrics import AllMetrics

WEIGHTS = {
    "dcf": 0.40,
    "valuation": 0.20,
    "quality": 0.20,
    "momentum": 0.20,
}

BUY_THRESHOLD = 20
SELL_THRESHOLD = -20


def _clamp(value: float, lo: float = -100, hi: float = 100) -> float:
    return max(lo, min(hi, value))


@dataclass
class SubScore:
    score: Optional[float]  # -100..100, None if not enough data
    rationale: str


@dataclass
class ScoreBreakdown:
    dcf: SubScore
    valuation: SubScore
    quality: SubScore
    momentum: SubScore
    total_score: Optional[float]
    verdict: str
    verdict_detail: str


def score_dcf(dcf_result: DCFResult) -> SubScore:
    if dcf_result.upside_pct is None:
        return SubScore(None, "DCF could not be computed (missing financial data).")
    # +/-30% upside maps to the full +/-100 score range.
    score = _clamp((dcf_result.upside_pct / 0.30) * 100)
    direction = "upside" if dcf_result.upside_pct >= 0 else "downside"
    rationale = f"DCF implies {abs(dcf_result.upside_pct):.1%} {direction} vs. current price."
    return SubScore(score, rationale)


def score_valuation(metrics: AllMetrics) -> SubScore:
    v = metrics.valuation
    b = v.benchmark
    pairs = [
        (v.pe_trailing, b.get("pe")),
        (v.peg, b.get("peg")),
        (v.pb, b.get("pb")),
        (v.ev_ebitda, b.get("ev_ebitda")),
        (v.ps, b.get("ps")),
    ]
    diffs = []
    for actual, bench in pairs:
        if actual is None or not bench:
            continue
        # Positive = cheaper than sector benchmark (bullish); clamp any single
        # metric's contribution so one wildly distorted multiple (e.g. PEG on
        # a barely-profitable company) can't dominate the average.
        diffs.append(_clamp(((bench - actual) / bench) * 100, -150, 150))

    if not diffs:
        return SubScore(None, "Not enough valuation multiples available to compare against sector.")

    avg = sum(diffs) / len(diffs)
    score = _clamp(avg)
    cheap_or_rich = "cheaper" if score >= 0 else "more expensive"
    rationale = f"Trading {cheap_or_rich} than {v.sector} sector norms across {len(diffs)} valuation multiple(s)."
    return SubScore(score, rationale)


def score_quality(metrics: AllMetrics) -> SubScore:
    p, h = metrics.profitability, metrics.health
    points = []

    # Each tier below is a simple, documented rule of thumb, not a
    # statistically fitted threshold.
    if p.roe is not None:
        points.append(100 if p.roe > 0.20 else 50 if p.roe > 0.12 else 0 if p.roe > 0.05 else -50)
    if p.roic is not None:
        points.append(100 if p.roic > 0.15 else 50 if p.roic > 0.09 else 0 if p.roic > 0.04 else -50)
    if p.operating_margin is not None:
        points.append(100 if p.operating_margin > 0.25 else 50 if p.operating_margin > 0.12 else 0 if p.operating_margin > 0.03 else -50)
    if p.net_margin is not None:
        points.append(100 if p.net_margin > 0.18 else 50 if p.net_margin > 0.08 else 0 if p.net_margin > 0 else -50)
    if h.debt_to_equity is not None:
        points.append(100 if h.debt_to_equity < 0.5 else 50 if h.debt_to_equity < 1.0 else 0 if h.debt_to_equity < 2.0 else -50)
    if h.current_ratio is not None:
        points.append(100 if h.current_ratio > 2.0 else 50 if h.current_ratio > 1.2 else 0 if h.current_ratio > 0.8 else -50)

    if not points:
        return SubScore(None, "Not enough fundamental data available to assess quality.")

    score = _clamp(sum(points) / len(points))
    tier = "strong" if score >= 40 else "weak" if score <= -20 else "mixed"
    rationale = f"Profitability and balance-sheet health look {tier} ({len(points)} factor(s) assessed)."
    return SubScore(score, rationale)


def score_momentum(metrics: AllMetrics) -> SubScore:
    t = metrics.technicals
    points = []

    if t.above_sma_50 is not None and t.above_sma_200 is not None:
        if t.above_sma_50 and t.above_sma_200:
            points.append(100)
        elif not t.above_sma_50 and not t.above_sma_200:
            points.append(-100)
        else:
            points.append(0)  # mixed trend signal

    if t.rsi_14 is not None:
        # Overbought/oversold is a mean-reversion signal, not pure trend, so
        # it only gets a moderate weight within this sub-score.
        if t.rsi_14 >= 70:
            points.append(-30)
        elif t.rsi_14 <= 30:
            points.append(30)
        else:
            points.append(0)

    if t.week52_position is not None:
        # Near the 52-week high = confirmed uptrend; near the low = confirmed
        # downtrend. Scaled linearly around the midpoint.
        points.append(_clamp((t.week52_position - 0.5) * 200))

    if not points:
        return SubScore(None, "Not enough price history available to assess momentum.")

    score = _clamp(sum(points) / len(points))
    trend = "bullish" if score >= 20 else "bearish" if score <= -20 else "mixed/neutral"
    rationale = f"Price trend and technicals look {trend}."
    return SubScore(score, rationale)


def compute_score(metrics: AllMetrics, dcf_result: DCFResult) -> ScoreBreakdown:
    dcf_sub = score_dcf(dcf_result)
    val_sub = score_valuation(metrics)
    qual_sub = score_quality(metrics)
    mom_sub = score_momentum(metrics)

    subs = {"dcf": dcf_sub, "valuation": val_sub, "quality": qual_sub, "momentum": mom_sub}
    available = {k: s for k, s in subs.items() if s.score is not None}

    if not available:
        return ScoreBreakdown(dcf_sub, val_sub, qual_sub, mom_sub, None, "HOLD", "Insufficient data to generate a rating.")

    # Re-normalize weights across whatever sub-scores are actually available,
    # so a missing DCF (e.g. no financials for a newly listed company)
    # doesn't silently zero out 40% of the score instead of redistributing it.
    weight_sum = sum(WEIGHTS[k] for k in available)
    total = sum(WEIGHTS[k] * s.score for k, s in available.items()) / weight_sum
    total = round(total, 1)

    if total >= BUY_THRESHOLD:
        verdict = "BUY"
    elif total <= SELL_THRESHOLD:
        verdict = "SELL"
    else:
        verdict = "HOLD"

    if dcf_sub.score is not None:
        detail = f"{verdict} — DCF implies {dcf_result.upside_pct:+.1%} vs. current price (composite score {total:+.0f}/100)."
    else:
        detail = f"{verdict} — composite score {total:+.0f}/100 (DCF unavailable)."

    return ScoreBreakdown(dcf_sub, val_sub, qual_sub, mom_sub, total, verdict, detail)
