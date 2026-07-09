"""
Equity Research Dashboard - Streamlit entry point.

Layout / control flow only. All data fetching lives in src/data_fetch.py,
all calculations in src/metrics.py, src/dcf.py, and src/scoring.py, and all
color/formatting rules in src/styling.py - this file just wires them
together into a page.
"""
from __future__ import annotations

from typing import Optional

import plotly.graph_objects as go
import streamlit as st

from src import dcf, metrics, scoring, styling
from src.data_fetch import DataFetchError, TickerNotFoundError, load_stock_bundle, search_tickers

st.set_page_config(page_title="Equity Research Dashboard", layout="wide", page_icon="▲")
st.markdown(styling.CARD_CSS, unsafe_allow_html=True)

if "selected_symbol" not in st.session_state:
    st.session_state.selected_symbol = "AAPL"


# ---------------------------------------------------------------------------
# Search
# ---------------------------------------------------------------------------
def render_search() -> None:
    st.markdown(
        '<div class="app-header">'
        '<span class="mark">&gt;_</span>'
        '<span class="title">Equity Research Terminal</span>'
        f"{styling.live_badge_html()}"
        "</div>",
        unsafe_allow_html=True,
    )
    col_search, col_pick = st.columns([2, 2])

    with col_search:
        query = st.text_input(
            "Search ticker or company name",
            placeholder="e.g. AAPL, Microsoft, tesla...",
            key="search_query",
        )

    with col_pick:
        if query and len(query.strip()) >= 1:
            results = search_tickers(query)
            if results:
                options = {f"{r['symbol']} — {r['name']} ({r['exchange']})": r["symbol"] for r in results}
                choice = st.selectbox("Matches", list(options.keys()), key="search_results")
                if st.button("Load", key="load_btn", type="primary"):
                    st.session_state.selected_symbol = options[choice]
            else:
                st.caption("No matches found.")

    st.caption(
        f"Currently viewing **{st.session_state.selected_symbol}**  •  "
        "Try: AAPL · MSFT · TSLA · NVDA · JPM"
    )


# ---------------------------------------------------------------------------
# Verdict banner
# ---------------------------------------------------------------------------
def render_verdict_banner(score: scoring.ScoreBreakdown) -> None:
    color = styling.verdict_color(score.verdict)
    st.markdown(
        styling.verdict_banner_html(score.verdict, score.verdict_detail, color),
        unsafe_allow_html=True,
    )

    cols = st.columns(4)
    sub_labels = [
        ("DCF Fair Value", score.dcf, "40% weight"),
        ("Relative Valuation", score.valuation, "20% weight"),
        ("Fundamental Quality", score.quality, "20% weight"),
        ("Momentum", score.momentum, "20% weight"),
    ]
    for col, (label, sub, weight_note) in zip(cols, sub_labels):
        color = styling.score_color(sub.score)
        value_str = f"{sub.score:+.0f}" if sub.score is not None else "N/A"
        with col:
            st.markdown(
                styling.metric_card_html(label, value_str, color, f"{sub.rationale} ({weight_note})"),
                unsafe_allow_html=True,
            )


# ---------------------------------------------------------------------------
# Metric cards
# ---------------------------------------------------------------------------
def render_valuation(m: metrics.ValuationMetrics) -> None:
    st.markdown('<div class="section-header">Valuation</div>', unsafe_allow_html=True)
    b = m.benchmark
    items = [
        ("P/E (Trailing)", m.pe_trailing, b.get("pe"), True, styling.fmt_ratio(m.pe_trailing)),
        ("P/E (Forward)", m.pe_forward, b.get("pe"), True, styling.fmt_ratio(m.pe_forward)),
        ("PEG Ratio", m.peg, b.get("peg"), True, styling.fmt_ratio(m.peg)),
        ("P/B", m.pb, b.get("pb"), True, styling.fmt_ratio(m.pb)),
        ("EV/EBITDA", m.ev_ebitda, b.get("ev_ebitda"), True, styling.fmt_ratio(m.ev_ebitda)),
        ("P/S", m.ps, b.get("ps"), True, styling.fmt_ratio(m.ps)),
    ]
    cols = st.columns(len(items))
    for col, (label, actual, bench, lower_better, display) in zip(cols, items):
        color = styling.relative_color(actual, bench, lower_better)
        sub = f"Sector ({m.sector}) avg ~{bench:.1f}x" if bench else ""
        with col:
            st.markdown(styling.metric_card_html(label, display, color, sub), unsafe_allow_html=True)


def render_profitability(p: metrics.ProfitabilityMetrics) -> None:
    st.markdown('<div class="section-header">Profitability</div>', unsafe_allow_html=True)
    items = [
        ("ROE", p.roe, 0.20, 0.12, styling.fmt_pct(p.roe)),
        ("ROIC", p.roic, 0.15, 0.09, styling.fmt_pct(p.roic)),
        ("Gross Margin", p.gross_margin, 0.45, 0.25, styling.fmt_pct(p.gross_margin)),
        ("Operating Margin", p.operating_margin, 0.25, 0.12, styling.fmt_pct(p.operating_margin)),
        ("Net Margin", p.net_margin, 0.18, 0.08, styling.fmt_pct(p.net_margin)),
    ]
    cols = st.columns(len(items))
    for col, (label, value, green_cut, amber_cut, display) in zip(cols, items):
        color = styling.tiered_color(value, green_cut, amber_cut, higher_is_better=True)
        with col:
            st.markdown(styling.metric_card_html(label, display, color), unsafe_allow_html=True)


def render_growth(g: metrics.GrowthMetrics) -> None:
    st.markdown('<div class="section-header">Growth</div>', unsafe_allow_html=True)
    items = [
        ("Revenue Growth (YoY)", g.revenue_growth_yoy, 0.15, 0.05),
        ("Revenue CAGR (3yr)", g.revenue_cagr_3y, 0.12, 0.04),
        ("EPS Growth (YoY)", g.eps_growth_yoy, 0.15, 0.05),
        ("EPS CAGR (3yr)", g.eps_cagr_3y, 0.12, 0.04),
    ]
    cols = st.columns(len(items))
    for col, (label, value, green_cut, amber_cut) in zip(cols, items):
        color = styling.tiered_color(value, green_cut, amber_cut, higher_is_better=True)
        with col:
            st.markdown(styling.metric_card_html(label, styling.fmt_pct(value), color), unsafe_allow_html=True)


def render_health(h: metrics.FinancialHealthMetrics) -> None:
    st.markdown('<div class="section-header">Financial Health</div>', unsafe_allow_html=True)
    cols = st.columns(4)
    with cols[0]:
        color = styling.tiered_color(h.debt_to_equity, 0.5, 1.0, higher_is_better=False)
        st.markdown(styling.metric_card_html("Debt / Equity", styling.fmt_ratio(h.debt_to_equity), color), unsafe_allow_html=True)
    with cols[1]:
        color = styling.tiered_color(h.current_ratio, 2.0, 1.2, higher_is_better=True)
        st.markdown(styling.metric_card_html("Current Ratio", styling.fmt_ratio(h.current_ratio), color), unsafe_allow_html=True)
    with cols[2]:
        color = styling.tiered_color(h.interest_coverage, 8.0, 3.0, higher_is_better=True)
        st.markdown(styling.metric_card_html("Interest Coverage", styling.fmt_ratio(h.interest_coverage), color), unsafe_allow_html=True)
    with cols[3]:
        color = styling.tiered_color(h.free_cash_flow, 1, 0, higher_is_better=True)  # green if positive, red if negative
        st.markdown(styling.metric_card_html("Free Cash Flow", styling.fmt_compact(h.free_cash_flow), color), unsafe_allow_html=True)


def render_technicals(t: metrics.TechnicalMetrics) -> None:
    st.markdown('<div class="section-header">Momentum / Technicals</div>', unsafe_allow_html=True)
    cols = st.columns(4)
    with cols[0]:
        color = styling.GREEN if t.above_sma_50 else styling.RED if t.above_sma_50 is not None else styling.NEUTRAL
        sub = f"Price {styling.fmt_price(t.price)} vs SMA {styling.fmt_price(t.sma_50)}"
        st.markdown(styling.metric_card_html("50-Day MA", "Above" if t.above_sma_50 else "Below" if t.above_sma_50 is not None else "N/A", color, sub), unsafe_allow_html=True)
    with cols[1]:
        color = styling.GREEN if t.above_sma_200 else styling.RED if t.above_sma_200 is not None else styling.NEUTRAL
        sub = f"Price {styling.fmt_price(t.price)} vs SMA {styling.fmt_price(t.sma_200)}"
        st.markdown(styling.metric_card_html("200-Day MA", "Above" if t.above_sma_200 else "Below" if t.above_sma_200 is not None else "N/A", color, sub), unsafe_allow_html=True)
    with cols[2]:
        color = styling.rsi_color(t.rsi_14)
        rsi_label = "Overbought" if (t.rsi_14 and t.rsi_14 >= 70) else "Oversold" if (t.rsi_14 and t.rsi_14 <= 30) else "Neutral"
        st.markdown(styling.metric_card_html("RSI (14)", f"{t.rsi_14:.1f}" if t.rsi_14 is not None else "N/A", color, rsi_label), unsafe_allow_html=True)
    with cols[3]:
        color = styling.tiered_color(t.volume_vs_avg, 1.5, 0.7, higher_is_better=True)
        st.markdown(styling.metric_card_html("Volume vs Avg", f"{t.volume_vs_avg:.2f}x" if t.volume_vs_avg is not None else "N/A", color), unsafe_allow_html=True)

    cols2 = st.columns(3)
    with cols2[0]:
        st.markdown(styling.metric_card_html("Beta", styling.fmt_ratio(t.beta), styling.NEUTRAL), unsafe_allow_html=True)
    with cols2[1]:
        pos_pct = f"{t.week52_position * 100:.0f}%" if t.week52_position is not None else "N/A"
        color = styling.tiered_color(t.week52_position, 0.75, 0.35, higher_is_better=True)
        st.markdown(styling.metric_card_html("52-Wk Range Position", pos_pct, color, f"Low {styling.fmt_price(t.week52_low)} · High {styling.fmt_price(t.week52_high)}"), unsafe_allow_html=True)
    with cols2[2]:
        st.markdown(styling.metric_card_html("Current Price", styling.fmt_price(t.price), styling.NEUTRAL), unsafe_allow_html=True)


def render_income(inc: metrics.IncomeMetrics) -> None:
    st.markdown('<div class="section-header">Income</div>', unsafe_allow_html=True)
    cols = st.columns(2)
    with cols[0]:
        color = styling.tiered_color(inc.dividend_yield, 0.02, 0.005, higher_is_better=True) if inc.dividend_yield else styling.NEUTRAL
        st.markdown(styling.metric_card_html("Dividend Yield", styling.fmt_pct(inc.dividend_yield), color), unsafe_allow_html=True)
    with cols[1]:
        color = styling.tiered_color(inc.payout_ratio, 1.5, 1.5, higher_is_better=False) if inc.payout_ratio else styling.NEUTRAL
        # A payout ratio > 100% (unsustainable) should read red; > 60% amber; below that green.
        if inc.payout_ratio is not None:
            color = styling.GREEN if inc.payout_ratio <= 0.6 else styling.AMBER if inc.payout_ratio <= 1.0 else styling.RED
        st.markdown(styling.metric_card_html("Payout Ratio", styling.fmt_pct(inc.payout_ratio), color), unsafe_allow_html=True)


# ---------------------------------------------------------------------------
# Price chart
# ---------------------------------------------------------------------------
def render_price_chart(history_1y, technicals: metrics.TechnicalMetrics) -> None:
    st.markdown('<div class="section-header">Price Chart (1Y)</div>', unsafe_allow_html=True)
    closes = history_1y["Close"]
    fig = go.Figure()
    fig.add_trace(go.Scatter(x=history_1y.index, y=closes, name="Close", line=dict(color=styling.ACCENT, width=1.6)))
    if len(closes) >= 50:
        fig.add_trace(go.Scatter(x=history_1y.index, y=closes.rolling(50).mean(), name="SMA 50", line=dict(color=styling.AMBER, width=1.2)))
    if len(closes) >= 200:
        fig.add_trace(go.Scatter(x=history_1y.index, y=closes.rolling(200).mean(), name="SMA 200", line=dict(color=styling.RED, width=1.2)))
    fig.update_layout(
        height=380,
        margin=dict(l=10, r=10, t=10, b=10),
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(0,0,0,0)",
        font=dict(family="JetBrains Mono, monospace", color="#8a93a6", size=11),
        legend=dict(orientation="h", yanchor="bottom", y=1.02),
        xaxis=dict(gridcolor="rgba(255,255,255,0.06)"),
        yaxis=dict(gridcolor="rgba(255,255,255,0.06)"),
    )
    st.plotly_chart(fig, use_container_width=True)


# ---------------------------------------------------------------------------
# DCF section
# ---------------------------------------------------------------------------
def render_dcf(bundle, base: dcf.DCFBaseInputs) -> dcf.DCFResult:
    st.markdown('<div class="section-header">DCF Valuation</div>', unsafe_allow_html=True)

    if base.base_revenue is None or base.shares_outstanding is None:
        st.warning("Not enough financial statement data to run a DCF for this ticker.")
        return dcf.DCFResult([], [], [], [], [], 0, 0, 0, 0, None, base.current_price, None)

    st.caption(
        "Adjust the assumptions below. Defaults are derived from historical financials "
        "(3-yr revenue CAGR, trailing operating margin) and a CAPM-based WACC estimate."
    )

    def _clamped_default_pct(value: Optional[float], fallback: float, lo: float, hi: float, step: float) -> float:
        # st.slider's `format` only stringifies the raw value - it does not
        # multiply by 100 for a "%" suffix, so a fraction like 0.025 would
        # display as "0.03%" instead of "2.50%". To get correct on-screen
        # numbers, every DCF slider operates natively in percentage-point
        # units (e.g. 2.5 means 2.5%) and we divide by 100 only when the
        # value is used in the actual DCF math below.
        #
        # This also defends against slider crashes/console warnings when a
        # real ticker's historical ratios (CAGR, margin, beta-driven WACC)
        # fall outside the slider's normal range or don't land on a `step`
        # multiple from `lo` - clamp and snap to the step grid rather than
        # let st.slider choke on an unreachable initial value.
        v = (value * 100) if value is not None else fallback
        v = min(max(v, lo), hi)
        v = lo + round((v - lo) / step) * step
        return float(round(min(max(v, lo), hi), 4))

    c1, c2, c3, c4 = st.columns(4)
    with c1:
        growth_pct = st.slider(
            "Revenue growth rate (Yrs 1-5)",
            min_value=-20.0, max_value=50.0,
            value=_clamped_default_pct(base.suggested_growth_rate, 5.0, -20.0, 50.0, 0.5),
            step=0.5, format="%.1f%%",
            key="dcf_growth",
        )
    with c2:
        terminal_growth_pct = st.slider(
            "Terminal growth rate",
            min_value=0.0, max_value=5.0,
            value=dcf.TERMINAL_GROWTH_DEFAULT * 100,
            step=0.25, format="%.2f%%",
            key="dcf_terminal_growth",
        )
    with c3:
        wacc_pct = st.slider(
            "WACC (discount rate)",
            min_value=3.0, max_value=25.0,
            value=_clamped_default_pct(base.suggested_wacc, 9.0, 3.0, 25.0, 0.25),
            step=0.25, format="%.2f%%",
            key="dcf_wacc",
        )
    with c4:
        op_margin_pct = st.slider(
            "Operating margin assumption",
            min_value=0.0, max_value=60.0,
            value=_clamped_default_pct(base.base_operating_margin, 15.0, 0.0, 60.0, 0.5),
            step=0.5, format="%.1f%%",
            key="dcf_op_margin",
        )

    growth = growth_pct / 100
    terminal_growth = terminal_growth_pct / 100
    wacc = wacc_pct / 100
    op_margin = op_margin_pct / 100

    if wacc <= terminal_growth:
        st.error("WACC must be greater than the terminal growth rate for the terminal value to be finite.")
        return dcf.DCFResult([], [], [], [], [], 0, 0, 0, 0, None, base.current_price, None)

    assumptions = dcf.DCFAssumptions(
        revenue_growth_rate=growth,
        terminal_growth_rate=terminal_growth,
        wacc=wacc,
        operating_margin=op_margin,
    )
    result = dcf.run_dcf(base, assumptions)

    r1, r2, r3 = st.columns(3)
    with r1:
        st.markdown(styling.metric_card_html("Implied Fair Value / Share", styling.fmt_price(result.fair_value_per_share), styling.NEUTRAL), unsafe_allow_html=True)
    with r2:
        st.markdown(styling.metric_card_html("Current Price", styling.fmt_price(result.current_price), styling.NEUTRAL), unsafe_allow_html=True)
    with r3:
        color = styling.GREEN if (result.upside_pct or 0) >= 0 else styling.RED
        st.markdown(styling.metric_card_html("Implied Upside / Downside", styling.fmt_pct(result.upside_pct) if result.upside_pct is not None else "N/A", color), unsafe_allow_html=True)

    with st.expander("Projected cash flows"):
        proj_df = {
            "Year": [f"Year {y}" for y in result.years],
            "Revenue": [styling.fmt_compact(v) for v in result.projected_revenue],
            "EBIT": [styling.fmt_compact(v) for v in result.projected_ebit],
            "Unlevered FCF": [styling.fmt_compact(v) for v in result.projected_fcff],
            "PV of FCF": [styling.fmt_compact(v) for v in result.discounted_fcff],
        }
        st.dataframe(proj_df, use_container_width=True, hide_index=True)

        def _md_safe(v: Optional[float]) -> str:
            # Escape "$" so Streamlit's markdown renderer doesn't treat a pair
            # of dollar signs on this line as inline-LaTeX math delimiters
            # (it silently mangles the text between them).
            return styling.fmt_compact(v).replace("$", r"\$")

        st.caption(
            f"Terminal value: {_md_safe(result.terminal_value)}  •  "
            f"PV of terminal value: {_md_safe(result.discounted_terminal_value)}  •  "
            f"Enterprise value: {_md_safe(result.enterprise_value)}  •  "
            f"Equity value: {_md_safe(result.equity_value)}"
        )

    st.markdown("**Sensitivity: implied fair value/share (WACC × terminal growth rate)**")
    sens_df = dcf.sensitivity_table(base, assumptions)

    def _cell_style(fair_value) -> str:
        # Color each cell the same way as the rest of the app: green/amber/red
        # relative to the current price, not a generic colormap.
        if fair_value is None or result.current_price is None:
            return ""
        color = styling.relative_color(result.current_price, fair_value, lower_is_better=True)
        return f"background-color: {color}22; color: {color};"

    st.dataframe(
        sens_df.style.format("${:,.0f}", na_rep="N/A").map(_cell_style),
        use_container_width=True,
    )
    st.caption("Rows = WACC, columns = terminal growth rate.")

    return result


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------
def main() -> None:
    render_search()
    symbol = st.session_state.selected_symbol

    try:
        with st.spinner(f"Loading {symbol}..."):
            bundle = load_stock_bundle(symbol)
    except TickerNotFoundError as e:
        st.error(f"LOOKUP FAILED — {e}")
        st.info("Double-check the ticker symbol, or use the search bar above to find the right one.")
        return
    except DataFetchError as e:
        st.error(f"FEED ERROR — {e}")
        st.info("This is usually a transient Yahoo Finance issue or rate limit — try again in a minute.")
        return

    company_name = bundle.info.get("longName") or bundle.info.get("shortName") or bundle.symbol
    st.markdown(
        f'<h2 style="margin-bottom:0.9rem;">{company_name} '
        f'<span class="ticker-chip">{bundle.symbol}</span></h2>',
        unsafe_allow_html=True,
    )

    all_metrics = metrics.compute_all_metrics(bundle)
    base_inputs = dcf.derive_base_inputs(bundle)

    # The verdict banner needs the DCF result, but the DCF's sliders should
    # visually sit below the metric cards. st.container() reserves a slot in
    # the page now; we render the DCF (which needs to run first to pick up
    # live slider values) and then fill this reserved slot with content
    # computed afterward - Streamlit places it at the reserved position, not
    # at the point in the script where it was written. (st.empty() would not
    # work here: it only keeps the *last* element written into it, so the
    # banner title and the sub-score cards can't share one.)
    placeholder_banner = st.container()
    placeholder_valuation = st.container()

    dcf_result = render_dcf(bundle, base_inputs)
    score = scoring.compute_score(all_metrics, dcf_result)

    with placeholder_banner:
        render_verdict_banner(score)

    with placeholder_valuation:
        render_valuation(all_metrics.valuation)
        render_profitability(all_metrics.profitability)
        render_growth(all_metrics.growth)
        render_health(all_metrics.health)
        render_technicals(all_metrics.technicals)
        render_income(all_metrics.income)
        render_price_chart(bundle.history_1y, all_metrics.technicals)

    st.divider()
    st.caption(
        "Data via Yahoo Finance (yfinance) — may be delayed and is provided for research/"
        "educational purposes only. This is not financial advice. See README for details."
    )


if __name__ == "__main__":
    main()
