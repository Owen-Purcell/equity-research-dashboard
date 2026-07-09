# Equity Research Dashboard

A real-time-ish equity research dashboard: search a ticker, get a color-coded
metrics dashboard (valuation, profitability, growth, financial health,
momentum/technicals, income), an interactive DCF valuation with a sensitivity
table, and a weighted BUY / HOLD / SELL verdict.

> **Not financial advice.** This tool is for research and educational
> purposes only. Data comes from Yahoo Finance via the free `yfinance`
> library, which is unofficial, can be delayed 15-20 minutes, and can break
> without notice if Yahoo changes their site. Sector benchmark multiples and
> DCF assumptions are simplified shortcuts/metrics, not analyst-grade estimates.

## Setup

Link: https://equity-research-dashboard-obpurcell.streamlit.app/ 
Requires Python 3.9+ (tested on 3.9.6; 3.10+ recommended if available).

```bash
cd equity-research-dashboard
python3 -m venv venv
source venv/bin/activate        # Windows: venv\Scripts\activate
pip install -r requirements.txt
```

## Run

```bash
streamlit run app.py
```

Streamlit will open the dashboard at `http://localhost:8501`. Search for a
ticker or company name at the top, pick a match, click **Load**.

## Project structure

```
app.py                # Streamlit page: layout, widgets, wiring
src/
  data_fetch.py        # All yfinance calls + st.cache_data caching + error handling
  metrics.py            # Valuation/profitability/growth/health/technicals calculations
  dcf.py                 # Unlevered FCF projection, terminal value, sensitivity grid
  scoring.py             # Weighted BUY/HOLD/SELL scoring
  styling.py             # Color rules + formatting + card/banner HTML
```

## How the DCF works

1. **Base year unlevered FCF** is built from the most recent income
   statement and cash flow statement:
   `FCFF = EBIT × (1 − tax rate) + D&A − CapEx − Δ Working Capital`
2. **Years 1-5** project revenue at a single growth rate (editable slider,
   defaulting to the 3-year historical revenue CAGR), hold operating margin
   at an editable assumption (defaulting to trailing operating margin), and
   hold D&A / CapEx / Δ NWC at their historical average % of revenue.
3. **Terminal value** (Gordon Growth): `FCF_year5 × (1 + terminal growth) / (WACC − terminal growth)`.
4. Everything is discounted back to present at **WACC** (editable slider,
   defaulting to a simplified CAPM estimate: `risk-free rate + beta × equity
   risk premium`, blended with an assumed after-tax cost of debt weighted by
   market cap vs. total debt).
5. **Enterprise value** = sum of discounted FCFs + discounted terminal
   value. **Equity value** = enterprise value − net debt. **Fair value per
   share** = equity value ÷ diluted shares outstanding.
6. The **sensitivity table** reruns this model across a grid of WACC ±2%
   and terminal growth ±1% around your chosen values.

This is a standard single-stage DCF — good for a directional read on whether
a stock is roughly cheap or expensive relative to its current price, not a
substitute for a full sell-side model with margin fade curves, multi-stage
growth, or segment-level detail.

## How the BUY/HOLD/SELL score works

Four sub-scores, each normalized to **-100 (bearish) to +100 (bullish)**,
combined with fixed weights (see `src/scoring.py` for the full rationale in
comments):

| Sub-score | Weight | What it measures |
|---|---|---|
| DCF fair value gap | 40% | `(fair value − price) / price`, scaled so ±30% maps to ±100 |
| Relative valuation | 20% | P/E, PEG, P/B, EV/EBITDA, P/S vs. sector-average benchmarks |
| Fundamental quality | 20% | ROE, ROIC, margins, debt/equity, current ratio vs. tiered thresholds |
| Momentum/technicals | 20% | Price vs. 50/200-day MA, RSI(14), position in 52-week range |

DCF gets the largest weight because it's the model's most direct estimate
of intrinsic value. The other three buckets exist to catch cases the DCF
alone can miss: relative valuation flags "priced for perfection" or
"cheap for a reason" situations if the DCF's own growth/WACC assumptions
are off; fundamental quality flags value traps (statistically cheap but
deteriorating businesses); momentum keeps a "cheap" stock in a confirmed
downtrend from generating a false-conviction BUY.

If any sub-score can't be computed (missing data), weights are
re-normalized across whatever is available rather than silently zeroing out
that portion of the score.

**Verdict thresholds:** total score ≥ +20 → **BUY**, ≤ -20 → **SELL**,
otherwise **HOLD**. The wide neutral band (-20 to +20) is intentional so a
"slightly above average" name reads as HOLD rather than a false-conviction
call.

Individual metric cards are also color-coded independently of the overall
verdict — valuation multiples are colored relative to a static sector
benchmark table (`SECTOR_BENCHMARKS` in `src/metrics.py`), and
profitability/growth/health/technical metrics use fixed, documented
thresholds in `src/styling.py`.

## Data & limitations

- **Provider:** `yfinance` (free, no API key). If you later get an Alpha
  Vantage / Financial Modeling Prep / Polygon.io key, `src/data_fetch.py` is
  the only file that talks to the network — swap the implementation there.
- **Caching:** responses are cached with `st.cache_data` for 60s (quotes),
  5 min (fundamentals/history), and 1 hour (financial statements) to avoid
  hammering Yahoo's endpoints and to keep the UI responsive while you move
  DCF sliders.
- **Sector benchmarks** are static, hand-set approximate multiples, not a
  live feed — used only for relative color-coding, not analysis.
- **Known gaps:** some tickers (ADRs, recent IPOs, foreign issuers) have
  incomplete `yfinance` fundamentals — affected metric cards will show
  "N/A" rather than a wrong number. Invalid/delisted tickers show an error
  message instead of a stack trace.

## Disclaimer

This project is provided for research and educational purposes only. It
does not constitute financial, investment, tax, or legal advice. The DCF
model, sector benchmarks, and scoring weights are simplified heuristics
built for illustration, not professional-grade equity research. Data may be
delayed, incomplete, or incorrect. Always do your own research and consult
a licensed financial advisor before making investment decisions.
