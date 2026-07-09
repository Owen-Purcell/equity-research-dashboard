"""
Pure calculations on top of a StockBundle. Nothing here touches the network -
everything is derived from the info dict / financial statements / price
history that data_fetch.py already retrieved. Keeping this network-free makes
it straightforward to unit test and to reuse from dcf.py and scoring.py.

Static sector benchmark multiples (SECTOR_BENCHMARKS below) are rough,
hand-set reference points used only to color-code cards ("cheap/expensive
relative to peers"). They are not live sector data - yfinance's free tier
doesn't expose that - so treat them as directional, not authoritative.
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Optional

import numpy as np
import pandas as pd

from src.data_fetch import StockBundle

# Approximate long-run average multiples by GICS sector, used only for
# relative color-coding of valuation cards. Sourced from typical historical
# ranges (roughly Damodaran/industry-average territory as of the mid-2020s),
# not a live feed.
SECTOR_BENCHMARKS = {
    "Technology":            {"pe": 28, "peg": 2.0, "pb": 8.0, "ev_ebitda": 18, "ps": 6.0},
    "Healthcare":            {"pe": 22, "peg": 1.8, "pb": 4.5, "ev_ebitda": 14, "ps": 3.0},
    "Financial Services":    {"pe": 14, "peg": 1.5, "pb": 1.5, "ev_ebitda": 12, "ps": 3.5},
    "Consumer Cyclical":     {"pe": 20, "peg": 1.7, "pb": 5.0, "ev_ebitda": 12, "ps": 1.5},
    "Consumer Defensive":    {"pe": 20, "peg": 2.2, "pb": 5.5, "ev_ebitda": 13, "ps": 1.5},
    "Industrials":           {"pe": 20, "peg": 1.8, "pb": 4.0, "ev_ebitda": 13, "ps": 1.8},
    "Energy":                {"pe": 12, "peg": 1.3, "pb": 1.8, "ev_ebitda": 6,  "ps": 1.2},
    "Utilities":             {"pe": 18, "peg": 2.5, "pb": 2.0, "ev_ebitda": 11, "ps": 2.5},
    "Real Estate":           {"pe": 18, "peg": 2.0, "pb": 2.0, "ev_ebitda": 15, "ps": 6.0},
    "Basic Materials":       {"pe": 15, "peg": 1.5, "pb": 2.2, "ev_ebitda": 8,  "ps": 1.5},
    "Communication Services": {"pe": 20, "peg": 1.8, "pb": 4.0, "ev_ebitda": 11, "ps": 3.5},
    "Default":               {"pe": 20, "peg": 1.8, "pb": 3.5, "ev_ebitda": 12, "ps": 2.5},
}


def _safe(value) -> Optional[float]:
    """Normalize yfinance's mix of None/NaN/valid-number into None-or-float."""
    if value is None:
        return None
    try:
        f = float(value)
    except (TypeError, ValueError):
        return None
    if math.isnan(f) or math.isinf(f):
        return None
    return f


def _row(df: pd.DataFrame, label: str) -> Optional[pd.Series]:
    if df is None or df.empty or label not in df.index:
        return None
    return df.loc[label]


def _latest(df: pd.DataFrame, label: str) -> Optional[float]:
    row = _row(df, label)
    if row is None or row.empty:
        return None
    return _safe(row.iloc[0])


def _cagr(latest: Optional[float], earliest: Optional[float], years: int) -> Optional[float]:
    if latest is None or earliest is None or earliest <= 0 or latest <= 0 or years <= 0:
        return None
    return (latest / earliest) ** (1 / years) - 1


@dataclass
class ValuationMetrics:
    pe_trailing: Optional[float] = None
    pe_forward: Optional[float] = None
    peg: Optional[float] = None
    pb: Optional[float] = None
    ev_ebitda: Optional[float] = None
    ps: Optional[float] = None
    sector: str = "Default"
    benchmark: dict = field(default_factory=dict)


@dataclass
class ProfitabilityMetrics:
    roe: Optional[float] = None
    roic: Optional[float] = None
    gross_margin: Optional[float] = None
    operating_margin: Optional[float] = None
    net_margin: Optional[float] = None


@dataclass
class GrowthMetrics:
    revenue_growth_yoy: Optional[float] = None
    revenue_cagr_3y: Optional[float] = None
    eps_growth_yoy: Optional[float] = None
    eps_cagr_3y: Optional[float] = None


@dataclass
class FinancialHealthMetrics:
    debt_to_equity: Optional[float] = None
    current_ratio: Optional[float] = None
    interest_coverage: Optional[float] = None
    free_cash_flow: Optional[float] = None


@dataclass
class TechnicalMetrics:
    price: Optional[float] = None
    sma_50: Optional[float] = None
    sma_200: Optional[float] = None
    above_sma_50: Optional[bool] = None
    above_sma_200: Optional[bool] = None
    rsi_14: Optional[float] = None
    volume: Optional[float] = None
    avg_volume: Optional[float] = None
    volume_vs_avg: Optional[float] = None  # ratio, 1.0 = in line with average
    beta: Optional[float] = None
    week52_high: Optional[float] = None
    week52_low: Optional[float] = None
    week52_position: Optional[float] = None  # 0 = at 52w low, 1 = at 52w high


@dataclass
class IncomeMetrics:
    dividend_yield: Optional[float] = None
    payout_ratio: Optional[float] = None


@dataclass
class AllMetrics:
    valuation: ValuationMetrics
    profitability: ProfitabilityMetrics
    growth: GrowthMetrics
    health: FinancialHealthMetrics
    technicals: TechnicalMetrics
    income: IncomeMetrics


def compute_valuation(info: dict) -> ValuationMetrics:
    sector = info.get("sector") or "Default"
    benchmark = SECTOR_BENCHMARKS.get(sector, SECTOR_BENCHMARKS["Default"])
    return ValuationMetrics(
        pe_trailing=_safe(info.get("trailingPE")),
        pe_forward=_safe(info.get("forwardPE")),
        peg=_safe(info.get("pegRatio") or info.get("trailingPegRatio")),
        pb=_safe(info.get("priceToBook")),
        ev_ebitda=_safe(info.get("enterpriseToEbitda")),
        ps=_safe(info.get("priceToSalesTrailing12Months")),
        sector=sector,
        benchmark=benchmark,
    )


def compute_profitability(info: dict, income_stmt: pd.DataFrame, balance_sheet: pd.DataFrame) -> ProfitabilityMetrics:
    ebit = _latest(income_stmt, "EBIT")
    pretax = _latest(income_stmt, "Pretax Income")
    tax = _latest(income_stmt, "Tax Provision")
    invested_capital = _latest(balance_sheet, "Invested Capital")

    roic = None
    if ebit is not None and invested_capital not in (None, 0):
        tax_rate = (tax / pretax) if (tax is not None and pretax not in (None, 0)) else 0.21
        tax_rate = min(max(tax_rate, 0.0), 0.45)  # clamp to a sane statutory-ish range
        nopat = ebit * (1 - tax_rate)
        roic = nopat / invested_capital

    return ProfitabilityMetrics(
        roe=_safe(info.get("returnOnEquity")),
        roic=roic,
        gross_margin=_safe(info.get("grossMargins")),
        operating_margin=_safe(info.get("operatingMargins")),
        net_margin=_safe(info.get("profitMargins")),
    )


def compute_growth(info: dict, income_stmt: pd.DataFrame) -> GrowthMetrics:
    rev_row = _row(income_stmt, "Total Revenue")
    eps_row = _row(income_stmt, "Diluted EPS")

    rev_cagr_3y = None
    if rev_row is not None and len(rev_row) >= 4:
        rev_cagr_3y = _cagr(_safe(rev_row.iloc[0]), _safe(rev_row.iloc[3]), 3)

    eps_yoy = None
    eps_cagr_3y = None
    if eps_row is not None and len(eps_row) >= 2:
        latest, prior = _safe(eps_row.iloc[0]), _safe(eps_row.iloc[1])
        if latest is not None and prior not in (None, 0):
            eps_yoy = (latest - prior) / abs(prior)
    if eps_row is not None and len(eps_row) >= 4:
        eps_cagr_3y = _cagr(_safe(eps_row.iloc[0]), _safe(eps_row.iloc[3]), 3)

    return GrowthMetrics(
        revenue_growth_yoy=_safe(info.get("revenueGrowth")),
        revenue_cagr_3y=rev_cagr_3y,
        eps_growth_yoy=_safe(info.get("earningsGrowth")) or eps_yoy,
        eps_cagr_3y=eps_cagr_3y,
    )


def compute_health(info: dict, income_stmt: pd.DataFrame) -> FinancialHealthMetrics:
    ebit = _latest(income_stmt, "EBIT")
    interest_expense = _latest(income_stmt, "Interest Expense")
    interest_coverage = None
    if ebit is not None and interest_expense not in (None, 0):
        interest_coverage = ebit / abs(interest_expense)

    # yfinance reports debtToEquity as a percentage (e.g. 79.5 == 0.795x); normalize to a ratio.
    d2e = _safe(info.get("debtToEquity"))
    if d2e is not None and d2e > 10:
        d2e = d2e / 100

    return FinancialHealthMetrics(
        debt_to_equity=d2e,
        current_ratio=_safe(info.get("currentRatio")),
        interest_coverage=interest_coverage,
        free_cash_flow=_safe(info.get("freeCashflow")),
    )


def _rsi(closes: pd.Series, period: int = 14) -> Optional[float]:
    if closes is None or len(closes) < period + 1:
        return None
    delta = closes.diff().dropna()
    gain = delta.clip(lower=0)
    loss = -delta.clip(upper=0)
    avg_gain = gain.rolling(period).mean()
    avg_loss = loss.rolling(period).mean()
    rs = avg_gain / avg_loss.replace(0, np.nan)
    rsi = 100 - (100 / (1 + rs))
    value = rsi.iloc[-1]
    return _safe(value)


def compute_technicals(info: dict, history_1y: pd.DataFrame) -> TechnicalMetrics:
    if history_1y is None or history_1y.empty:
        return TechnicalMetrics()

    closes = history_1y["Close"].dropna()
    price = _safe(info.get("currentPrice") or info.get("regularMarketPrice") or closes.iloc[-1])

    sma_50 = _safe(closes.rolling(50).mean().iloc[-1]) if len(closes) >= 50 else None
    sma_200 = _safe(closes.rolling(200).mean().iloc[-1]) if len(closes) >= 200 else None

    volumes = history_1y["Volume"].dropna()
    latest_volume = _safe(volumes.iloc[-1]) if not volumes.empty else None
    avg_volume = _safe(info.get("averageVolume")) or (
        _safe(volumes.tail(20).mean()) if len(volumes) >= 20 else None
    )
    volume_vs_avg = (latest_volume / avg_volume) if (latest_volume and avg_volume) else None

    week52_high = _safe(info.get("fiftyTwoWeekHigh")) or _safe(closes.max())
    week52_low = _safe(info.get("fiftyTwoWeekLow")) or _safe(closes.min())
    week52_position = None
    if price is not None and week52_high is not None and week52_low is not None and week52_high > week52_low:
        week52_position = (price - week52_low) / (week52_high - week52_low)

    return TechnicalMetrics(
        price=price,
        sma_50=sma_50,
        sma_200=sma_200,
        above_sma_50=(price > sma_50) if (price and sma_50) else None,
        above_sma_200=(price > sma_200) if (price and sma_200) else None,
        rsi_14=_rsi(closes, 14),
        volume=latest_volume,
        avg_volume=avg_volume,
        volume_vs_avg=volume_vs_avg,
        beta=_safe(info.get("beta")),
        week52_high=week52_high,
        week52_low=week52_low,
        week52_position=week52_position,
    )


def compute_income(info: dict) -> IncomeMetrics:
    div_yield = _safe(info.get("dividendYield"))
    # As of yfinance 0.2.x, `dividendYield` is always returned in
    # percentage-point units (e.g. 0.35 means 0.35%, 5.26 means 5.26%), not
    # as a fraction - verified directly against AAPL/KO/T/JNJ. A naive
    # ">1" threshold check misses low-yield names like AAPL (0.35), so
    # always divide by 100 here rather than guessing per-value.
    if div_yield is not None:
        div_yield = div_yield / 100
    return IncomeMetrics(
        dividend_yield=div_yield,
        payout_ratio=_safe(info.get("payoutRatio")),
    )


def compute_all_metrics(bundle: StockBundle) -> AllMetrics:
    return AllMetrics(
        valuation=compute_valuation(bundle.info),
        profitability=compute_profitability(bundle.info, bundle.income_stmt, bundle.balance_sheet),
        growth=compute_growth(bundle.info, bundle.income_stmt),
        health=compute_health(bundle.info, bundle.income_stmt),
        technicals=compute_technicals(bundle.info, bundle.history_1y),
        income=compute_income(bundle.info),
    )
