"""
Unlevered (FCFF) discounted cash flow model.

Base-year unlevered FCF is built up from the income statement / cash flow
statement:

    FCFF = EBIT * (1 - tax_rate) + D&A - CapEx - Delta(NWC)

Years 1-5 project revenue at a single (user-editable) growth rate, hold
operating margin at a user-editable assumption, and hold D&A / CapEx /
change-in-NWC at their historical average % of revenue. Year 5 FCFF feeds a
Gordon Growth terminal value, and everything is discounted back at WACC
(also user-editable, with a CAPM-based default).

This is intentionally a simplified textbook DCF (single-stage growth, no
margin fade curve) - good enough to sanity-check whether a stock is roughly
cheap or expensive, not a substitute for a full sell-side model.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Optional

import numpy as np
import pandas as pd

from src.data_fetch import StockBundle
from src.metrics import _row, _safe  # reuse the same safe-extraction helpers

PROJECTION_YEARS = 5

RISK_FREE_RATE_DEFAULT = 0.042   # ~long-run 10y UST proxy
EQUITY_RISK_PREMIUM_DEFAULT = 0.05
PRETAX_COST_OF_DEBT_DEFAULT = 0.055
TERMINAL_GROWTH_DEFAULT = 0.025  # roughly long-run nominal GDP growth


@dataclass
class DCFBaseInputs:
    """Figures pulled/derived from financial statements - not user-editable."""
    base_revenue: Optional[float] = None
    base_operating_margin: Optional[float] = None
    tax_rate: float = 0.21
    da_pct_revenue: Optional[float] = None
    capex_pct_revenue: Optional[float] = None
    nwc_change_pct_revenue: Optional[float] = None
    net_debt: Optional[float] = None
    shares_outstanding: Optional[float] = None
    current_price: Optional[float] = None
    suggested_growth_rate: Optional[float] = None
    suggested_wacc: float = 0.09


@dataclass
class DCFAssumptions:
    """User-editable via sliders in the UI."""
    revenue_growth_rate: float
    terminal_growth_rate: float = TERMINAL_GROWTH_DEFAULT
    wacc: float = 0.09
    operating_margin: float = 0.15


@dataclass
class DCFResult:
    years: list
    projected_revenue: list
    projected_ebit: list
    projected_fcff: list
    discounted_fcff: list
    terminal_value: float
    discounted_terminal_value: float
    enterprise_value: float
    equity_value: float
    fair_value_per_share: Optional[float]
    current_price: Optional[float]
    upside_pct: Optional[float]


def _avg_pct_of_revenue(numerator_row: Optional[pd.Series], revenue_row: Optional[pd.Series], years: int = 3) -> Optional[float]:
    if numerator_row is None or revenue_row is None:
        return None
    ratios = []
    for i in range(min(years, len(numerator_row), len(revenue_row))):
        num = _safe(numerator_row.iloc[i])
        rev = _safe(revenue_row.iloc[i])
        if num is not None and rev not in (None, 0):
            ratios.append(num / rev)
    if not ratios:
        return None
    return float(np.mean(ratios))


def derive_base_inputs(bundle: StockBundle) -> DCFBaseInputs:
    info = bundle.info
    income = bundle.income_stmt
    cashflow = bundle.cashflow

    revenue_row = _row(income, "Total Revenue")
    ebit_row = _row(income, "EBIT")
    pretax_row = _row(income, "Pretax Income")
    tax_row = _row(income, "Tax Provision")

    da_row = _row(cashflow, "Depreciation And Amortization")
    capex_row = _row(cashflow, "Capital Expenditure")  # reported negative
    nwc_row = _row(cashflow, "Change In Working Capital")

    base_revenue = _safe(revenue_row.iloc[0]) if revenue_row is not None and len(revenue_row) else None
    base_ebit = _safe(ebit_row.iloc[0]) if ebit_row is not None and len(ebit_row) else None
    base_operating_margin = (base_ebit / base_revenue) if (base_ebit is not None and base_revenue) else _safe(info.get("operatingMargins"))

    tax_rate = 0.21
    if pretax_row is not None and tax_row is not None and len(pretax_row) and len(tax_row):
        pretax = _safe(pretax_row.iloc[0])
        tax = _safe(tax_row.iloc[0])
        if pretax and tax is not None and pretax > 0:
            tax_rate = min(max(tax / pretax, 0.0), 0.45)

    da_pct = _avg_pct_of_revenue(da_row, revenue_row)
    capex_pct = _avg_pct_of_revenue(capex_row, revenue_row)  # negative (use of cash)
    nwc_pct = _avg_pct_of_revenue(nwc_row, revenue_row)

    total_debt = _safe(info.get("totalDebt")) or 0.0
    total_cash = _safe(info.get("totalCash")) or 0.0
    net_debt = total_debt - total_cash

    shares_outstanding = _safe(info.get("sharesOutstanding"))
    current_price = _safe(info.get("currentPrice") or info.get("regularMarketPrice"))

    revenue_growth_hist = _safe(info.get("revenueGrowth"))
    if revenue_row is not None and len(revenue_row) >= 4:
        latest, three_yr_ago = _safe(revenue_row.iloc[0]), _safe(revenue_row.iloc[3])
        if latest and three_yr_ago and three_yr_ago > 0:
            revenue_growth_hist = (latest / three_yr_ago) ** (1 / 3) - 1

    suggested_wacc = estimate_wacc(info, tax_rate)

    return DCFBaseInputs(
        base_revenue=base_revenue,
        base_operating_margin=base_operating_margin,
        tax_rate=tax_rate,
        da_pct_revenue=da_pct,
        capex_pct_revenue=capex_pct,
        nwc_change_pct_revenue=nwc_pct,
        net_debt=net_debt,
        shares_outstanding=shares_outstanding,
        current_price=current_price,
        suggested_growth_rate=revenue_growth_hist,
        suggested_wacc=suggested_wacc,
    )


def estimate_wacc(
    info: dict,
    tax_rate: float,
    risk_free_rate: float = RISK_FREE_RATE_DEFAULT,
    equity_risk_premium: float = EQUITY_RISK_PREMIUM_DEFAULT,
    pretax_cost_of_debt: float = PRETAX_COST_OF_DEBT_DEFAULT,
) -> float:
    """Simplified CAPM-based WACC: a reasonable default, not a precise estimate.

    cost_of_equity = risk_free + beta * equity_risk_premium
    weights = market cap vs total debt (book value proxy for debt)
    """
    beta = _safe(info.get("beta")) or 1.0
    cost_of_equity = risk_free_rate + beta * equity_risk_premium

    market_cap = _safe(info.get("marketCap")) or 0.0
    total_debt = _safe(info.get("totalDebt")) or 0.0
    total_capital = market_cap + total_debt

    if total_capital <= 0:
        return cost_of_equity

    weight_equity = market_cap / total_capital
    weight_debt = total_debt / total_capital
    after_tax_cost_of_debt = pretax_cost_of_debt * (1 - tax_rate)

    wacc = weight_equity * cost_of_equity + weight_debt * after_tax_cost_of_debt
    return float(min(max(wacc, 0.03), 0.25))  # clamp to a sane range


def run_dcf(base: DCFBaseInputs, assumptions: DCFAssumptions) -> DCFResult:
    if not base.base_revenue or not base.shares_outstanding:
        return DCFResult([], [], [], [], [], 0, 0, 0, 0, None, base.current_price, None)

    da_pct = base.da_pct_revenue if base.da_pct_revenue is not None else 0.03
    capex_pct = base.capex_pct_revenue if base.capex_pct_revenue is not None else -0.03
    nwc_pct = base.nwc_change_pct_revenue if base.nwc_change_pct_revenue is not None else 0.0

    years = list(range(1, PROJECTION_YEARS + 1))
    revenue = base.base_revenue
    projected_revenue, projected_ebit, projected_fcff, discounted_fcff = [], [], [], []

    for n in years:
        revenue = revenue * (1 + assumptions.revenue_growth_rate)
        ebit = revenue * assumptions.operating_margin
        nopat = ebit * (1 - base.tax_rate)
        da = revenue * da_pct
        capex = revenue * capex_pct  # already negative
        nwc_change = revenue * nwc_pct
        fcff = nopat + da + capex - nwc_change

        pv = fcff / ((1 + assumptions.wacc) ** n)

        projected_revenue.append(revenue)
        projected_ebit.append(ebit)
        projected_fcff.append(fcff)
        discounted_fcff.append(pv)

    terminal_fcff = projected_fcff[-1] * (1 + assumptions.terminal_growth_rate)
    denom = assumptions.wacc - assumptions.terminal_growth_rate
    terminal_value = terminal_fcff / denom if denom > 0 else float("nan")
    discounted_terminal_value = terminal_value / ((1 + assumptions.wacc) ** PROJECTION_YEARS) if denom > 0 else float("nan")

    enterprise_value = sum(discounted_fcff) + (discounted_terminal_value if denom > 0 else 0)
    equity_value = enterprise_value - (base.net_debt or 0.0)
    fair_value_per_share = equity_value / base.shares_outstanding if base.shares_outstanding else None

    upside_pct = None
    if fair_value_per_share is not None and base.current_price:
        upside_pct = (fair_value_per_share - base.current_price) / base.current_price

    return DCFResult(
        years=years,
        projected_revenue=projected_revenue,
        projected_ebit=projected_ebit,
        projected_fcff=projected_fcff,
        discounted_fcff=discounted_fcff,
        terminal_value=terminal_value,
        discounted_terminal_value=discounted_terminal_value,
        enterprise_value=enterprise_value,
        equity_value=equity_value,
        fair_value_per_share=fair_value_per_share,
        current_price=base.current_price,
        upside_pct=upside_pct,
    )


def sensitivity_table(
    base: DCFBaseInputs,
    assumptions: DCFAssumptions,
    wacc_range: Optional[list] = None,
    terminal_growth_range: Optional[list] = None,
) -> pd.DataFrame:
    """Grid of implied fair value/share across WACC (rows) x terminal growth (cols)."""
    if wacc_range is None:
        center = assumptions.wacc
        wacc_range = [center + d for d in (-0.02, -0.01, 0.0, 0.01, 0.02)]
    if terminal_growth_range is None:
        center_g = assumptions.terminal_growth_rate
        terminal_growth_range = [center_g + d for d in (-0.01, -0.005, 0.0, 0.005, 0.01)]

    rows = {}
    for w in wacc_range:
        row = {}
        for g in terminal_growth_range:
            if w <= g:
                row[f"{g:.1%}"] = None
                continue
            local_assumptions = DCFAssumptions(
                revenue_growth_rate=assumptions.revenue_growth_rate,
                terminal_growth_rate=g,
                wacc=w,
                operating_margin=assumptions.operating_margin,
            )
            result = run_dcf(base, local_assumptions)
            row[f"{g:.1%}"] = result.fair_value_per_share
        rows[f"{w:.1%}"] = row

    return pd.DataFrame.from_dict(rows, orient="index")
