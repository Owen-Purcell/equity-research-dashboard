"""
All network I/O to Yahoo Finance (via yfinance) lives here. Every public
function is wrapped in st.cache_data with a short TTL so repeated interaction
with sliders/widgets elsewhere in the app doesn't re-hit the network, and so a
transient Yahoo error doesn't take down the whole dashboard.
"""
from __future__ import annotations

import time
from dataclasses import dataclass, field

import pandas as pd
import streamlit as st
import yfinance as yf

QUOTE_TTL = 60          # price/quote data goes stale fastest
INFO_TTL = 300          # fundamentals (P/E, margins, etc.) change slowly intraday
HISTORY_TTL = 300
FINANCIALS_TTL = 3600   # statements only update quarterly/annually
SEARCH_TTL = 300


class TickerNotFoundError(Exception):
    """Raised when a symbol has no usable Yahoo Finance data."""


class DataFetchError(Exception):
    """Raised when yfinance itself errors out (network, rate limit, scraping break)."""


@dataclass
class StockBundle:
    """Everything the rest of the app needs for one ticker, fetched once."""

    symbol: str
    info: dict
    history_1y: pd.DataFrame
    history_5d: pd.DataFrame
    income_stmt: pd.DataFrame
    balance_sheet: pd.DataFrame
    cashflow: pd.DataFrame
    fetched_at: float = field(default_factory=time.time)


@st.cache_data(ttl=SEARCH_TTL, show_spinner=False)
def search_tickers(query: str, max_results: int = 8) -> list[dict]:
    """Autocomplete search. Returns [{symbol, name, exchange, type}, ...]."""
    query = (query or "").strip()
    if len(query) < 1:
        return []
    try:
        results = yf.Search(query, max_results=max_results).quotes
    except Exception:
        return []

    out = []
    for r in results:
        if r.get("quoteType") != "EQUITY":
            continue
        out.append(
            {
                "symbol": r.get("symbol", ""),
                "name": r.get("longname") or r.get("shortname") or r.get("symbol", ""),
                "exchange": r.get("exchDisp", ""),
                "sector": r.get("sectorDisp", ""),
            }
        )
    return out


@st.cache_data(ttl=INFO_TTL, show_spinner=False)
def _get_info(symbol: str) -> dict:
    try:
        info = yf.Ticker(symbol).get_info()
    except Exception as exc:  # network error, Yahoo schema change, etc.
        raise DataFetchError(f"Failed to fetch data for '{symbol}': {exc}") from exc

    # yfinance returns a near-empty dict (just a couple of keys) for bad symbols
    # instead of raising, so we have to detect that ourselves.
    if not info or info.get("regularMarketPrice") is None and info.get("currentPrice") is None:
        raise TickerNotFoundError(f"'{symbol}' is not a recognized ticker or has no price data.")
    return info


@st.cache_data(ttl=HISTORY_TTL, show_spinner=False)
def _get_history(symbol: str, period: str, interval: str) -> pd.DataFrame:
    try:
        hist = yf.Ticker(symbol).history(period=period, interval=interval, auto_adjust=True)
    except Exception as exc:
        raise DataFetchError(f"Failed to fetch price history for '{symbol}': {exc}") from exc
    return hist


@st.cache_data(ttl=FINANCIALS_TTL, show_spinner=False)
def _get_financials(symbol: str) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    try:
        t = yf.Ticker(symbol)
        income = t.financials if t.financials is not None else pd.DataFrame()
        balance = t.balance_sheet if t.balance_sheet is not None else pd.DataFrame()
        cash = t.cashflow if t.cashflow is not None else pd.DataFrame()
    except Exception as exc:
        raise DataFetchError(f"Failed to fetch financial statements for '{symbol}': {exc}") from exc
    return income, balance, cash


def load_stock_bundle(symbol: str) -> StockBundle:
    """Single entry point the app calls after a symbol is selected.

    Raises TickerNotFoundError for an invalid/delisted symbol and
    DataFetchError for transient network/API problems, so app.py can show
    the user a targeted message instead of a stack trace.
    """
    symbol = symbol.strip().upper()
    if not symbol:
        raise TickerNotFoundError("No ticker provided.")

    info = _get_info(symbol)
    hist_1y = _get_history(symbol, period="1y", interval="1d")
    hist_5d = _get_history(symbol, period="5d", interval="15m")
    income, balance, cash = _get_financials(symbol)

    if hist_1y.empty:
        raise TickerNotFoundError(f"No price history available for '{symbol}'.")

    return StockBundle(
        symbol=symbol,
        info=info,
        history_1y=hist_1y,
        history_5d=hist_5d,
        income_stmt=income,
        balance_sheet=balance,
        cashflow=cash,
    )
