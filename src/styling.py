"""
Centralized color rules and formatting helpers. Every card in app.py pulls
its color from here so the "green = bullish, red = bearish, amber = neutral"
rule is applied consistently everywhere instead of being re-implemented
per-widget.
"""
from __future__ import annotations

from typing import Optional

# Dark-mode fintech/security palette: vivid signal colors against a near-black
# base, tuned to stay legible on glass (translucent, blurred) surfaces rather
# than solid backgrounds.
GREEN = "#00e5a8"
AMBER = "#ffb020"
RED = "#ff3b5c"
NEUTRAL = "#64748b"  # used when there isn't enough data to judge
ACCENT = "#22d3ee"   # brand/info cyan - search, focus states, live indicators

BG_DEEP = "#05070d"
BG_PANEL = "#0c1120"

VERDICT_COLORS = {"BUY": GREEN, "HOLD": AMBER, "SELL": RED}


def verdict_color(verdict: str) -> str:
    return VERDICT_COLORS.get(verdict, NEUTRAL)


def score_color(score: Optional[float]) -> str:
    """Map a -100..100 sub-score onto the same green/amber/red bands as the verdict."""
    if score is None:
        return NEUTRAL
    if score >= 20:
        return GREEN
    if score <= -20:
        return RED
    return AMBER


def relative_color(actual: Optional[float], benchmark: Optional[float], lower_is_better: bool = True) -> str:
    """Color a metric relative to a benchmark (e.g. sector-average multiple).

    lower_is_better=True: green if actual well below benchmark (cheap),
    red if well above (expensive) - used for P/E, PEG, P/B, EV/EBITDA, P/S.
    """
    if actual is None or not benchmark:
        return NEUTRAL
    ratio = actual / benchmark
    if lower_is_better:
        if ratio <= 0.85:
            return GREEN
        if ratio <= 1.15:
            return AMBER
        return RED
    else:
        if ratio >= 1.15:
            return GREEN
        if ratio >= 0.85:
            return AMBER
        return RED


def tiered_color(value: Optional[float], green_cut: float, amber_cut: float, higher_is_better: bool = True) -> str:
    """Color a metric against fixed, documented absolute thresholds.

    higher_is_better=True: green if value >= green_cut, amber if >= amber_cut,
    else red (e.g. ROE, margins, current ratio, interest coverage).
    higher_is_better=False inverts the comparison (e.g. debt/equity).
    """
    if value is None:
        return NEUTRAL
    if higher_is_better:
        if value >= green_cut:
            return GREEN
        if value >= amber_cut:
            return AMBER
        return RED
    else:
        if value <= green_cut:
            return GREEN
        if value <= amber_cut:
            return AMBER
        return RED


def rsi_color(rsi: Optional[float]) -> str:
    """RSI is a band, not monotonic: extremes in either direction are notable,
    the 40-60 zone is neutral. Overbought reads amber (caution, not bearish)
    since it's still a sign of strong buying pressure; oversold reads green
    (potential value / reversion) matching the same logic used in scoring.py.
    """
    if rsi is None:
        return NEUTRAL
    if rsi >= 70:
        return AMBER
    if rsi <= 30:
        return GREEN
    if 40 <= rsi <= 60:
        return NEUTRAL
    return AMBER


def fmt_pct(value: Optional[float], decimals: int = 1) -> str:
    if value is None:
        return "N/A"
    return f"{value * 100:.{decimals}f}%"


def fmt_ratio(value: Optional[float], decimals: int = 2, suffix: str = "x") -> str:
    if value is None:
        return "N/A"
    return f"{value:.{decimals}f}{suffix}"


def fmt_price(value: Optional[float]) -> str:
    if value is None:
        return "N/A"
    return f"${value:,.2f}"


def fmt_compact(value: Optional[float]) -> str:
    """Large dollar figures (market cap, FCF, revenue) as e.g. $1.23T / $456.7B / $12.3M."""
    if value is None:
        return "N/A"
    abs_v = abs(value)
    sign = "-" if value < 0 else ""
    if abs_v >= 1e12:
        return f"{sign}${abs_v / 1e12:.2f}T"
    if abs_v >= 1e9:
        return f"{sign}${abs_v / 1e9:.2f}B"
    if abs_v >= 1e6:
        return f"{sign}${abs_v / 1e6:.2f}M"
    if abs_v >= 1e3:
        return f"{sign}${abs_v / 1e3:.2f}K"
    return f"{sign}${abs_v:,.2f}"


def fmt_number(value: Optional[float]) -> str:
    if value is None:
        return "N/A"
    return f"{value:,.0f}"


# Design system: dark-mode fintech/security terminal.
#   - Space Grotesk: geometric sans for headings, labels, UI chrome.
#   - JetBrains Mono: tabular figures for every number on the page, so metric
#     values line up and read like a market data terminal rather than prose.
#   - Glassmorphism: translucent, blurred panels over a fixed dark mesh
#     background so depth comes from blur/glow, not flat color blocks.
CARD_CSS = """
<style>
@import url('https://fonts.googleapis.com/css2?family=Space+Grotesk:wght@400;500;600;700&family=JetBrains+Mono:wght@400;500;600;700&display=swap');

:root {
    --bg-deep: #05070d;
    --bg-panel: #0c1120;
    --accent: #22d3ee;
    --border-glass: rgba(255, 255, 255, 0.08);
    --text-muted: #8a93a6;
}

html, body, [class*="css"] {
    font-family: 'Space Grotesk', -apple-system, sans-serif !important;
}

/* Fixed dark mesh backdrop: layered radial glows + a faint security-grid
   overlay, pinned behind the scrolling content via a fixed pseudo-layer. */
.stApp {
    background:
        radial-gradient(ellipse 80% 50% at 15% -10%, rgba(34, 211, 238, 0.12), transparent),
        radial-gradient(ellipse 60% 40% at 90% 10%, rgba(0, 229, 168, 0.08), transparent),
        radial-gradient(ellipse 70% 50% at 50% 110%, rgba(255, 59, 92, 0.06), transparent),
        var(--bg-deep) !important;
}
.stApp::before {
    content: "";
    position: fixed;
    inset: 0;
    pointer-events: none;
    z-index: 0;
    background-image:
        linear-gradient(rgba(255, 255, 255, 0.025) 1px, transparent 1px),
        linear-gradient(90deg, rgba(255, 255, 255, 0.025) 1px, transparent 1px);
    background-size: 44px 44px;
    mask-image: radial-gradient(ellipse 90% 70% at 50% 0%, black, transparent 75%);
}

h1, h2, h3, h4, .stMarkdown h1, .stMarkdown h2, .stMarkdown h3 {
    font-family: 'Space Grotesk', sans-serif !important;
    letter-spacing: -0.01em;
}

/* Tabular data: every figure on the page renders in monospace so decimals
   and signs align, matching a trading-terminal readout. */
p, span, div, .stMarkdown, [data-testid="stMetricValue"], [data-testid="stDataFrame"],
[data-testid="stSlider"] label, [data-testid="stSlider"] div {
    font-variant-numeric: tabular-nums;
}

/* ---------------------------------------------------------------------
   App header / brand mark
--------------------------------------------------------------------- */
.app-header {
    display: flex;
    align-items: baseline;
    gap: 0.7rem;
    margin-bottom: 0.2rem;
}
.app-header .mark {
    font-family: 'JetBrains Mono', monospace;
    font-weight: 700;
    font-size: 1.6rem;
    color: var(--accent);
    letter-spacing: -0.02em;
}
.app-header .title {
    font-size: 1.6rem;
    font-weight: 700;
    letter-spacing: 0.01em;
    text-transform: uppercase;
}
.live-badge {
    display: inline-flex;
    align-items: center;
    gap: 0.4rem;
    font-family: 'JetBrains Mono', monospace;
    font-size: 0.68rem;
    letter-spacing: 0.08em;
    text-transform: uppercase;
    color: var(--text-muted);
    border: 1px solid var(--border-glass);
    border-radius: 999px;
    padding: 0.2rem 0.6rem;
    margin-left: 0.5rem;
    vertical-align: middle;
}
.live-badge .dot {
    width: 6px;
    height: 6px;
    border-radius: 50%;
    background: #00e5a8;
    box-shadow: 0 0 6px 1px #00e5a8;
    animation: pulse-dot 2s ease-in-out infinite;
}
.ticker-chip {
    font-family: 'JetBrains Mono', monospace;
    font-size: 0.95rem;
    font-weight: 600;
    color: var(--accent);
    border: 1px solid color-mix(in srgb, var(--accent) 40%, var(--border-glass));
    border-radius: 8px;
    padding: 0.15rem 0.5rem;
    vertical-align: middle;
}
@keyframes pulse-dot {
    0%, 100% { opacity: 1; }
    50% { opacity: 0.35; }
}

/* ---------------------------------------------------------------------
   Glass metric cards
--------------------------------------------------------------------- */
.metric-card {
    position: relative;
    border-radius: 14px;
    padding: 0.9rem 1.1rem;
    margin-bottom: 0.6rem;
    background: rgba(255, 255, 255, 0.045);
    border: 1px solid var(--border-glass);
    border-top: 1px solid rgba(255, 255, 255, 0.14);
    backdrop-filter: blur(18px) saturate(140%);
    -webkit-backdrop-filter: blur(18px) saturate(140%);
    box-shadow:
        0 8px 24px -12px rgba(0, 0, 0, 0.6),
        0 0 0 1px rgba(0, 0, 0, 0.2),
        inset 0 1px 0 rgba(255, 255, 255, 0.04);
}
.metric-card::before {
    content: "";
    position: absolute;
    left: 0; top: 0.6rem; bottom: 0.6rem;
    width: 3px;
    border-radius: 3px;
    background: var(--card-color, #64748b);
    box-shadow: 0 0 10px 1px var(--card-color, transparent);
}
.metric-card .label {
    font-family: 'JetBrains Mono', monospace;
    font-size: 0.7rem;
    text-transform: uppercase;
    letter-spacing: 0.06em;
    color: var(--text-muted);
    margin-bottom: 0.25rem;
}
.metric-card .value {
    font-family: 'JetBrains Mono', monospace;
    font-size: 1.4rem;
    font-weight: 600;
    color: var(--card-color, inherit);
    letter-spacing: -0.01em;
}
.metric-card .sub {
    font-family: 'JetBrains Mono', monospace;
    font-size: 0.72rem;
    color: var(--text-muted);
    margin-top: 0.2rem;
}

/* ---------------------------------------------------------------------
   Verdict banner
--------------------------------------------------------------------- */
.verdict-banner {
    position: relative;
    border-radius: 18px;
    padding: 1.6rem 2rem;
    margin-bottom: 1.3rem;
    background: rgba(255, 255, 255, 0.05);
    border: 1px solid color-mix(in srgb, var(--banner-color, #64748b) 45%, var(--border-glass));
    backdrop-filter: blur(20px) saturate(150%);
    -webkit-backdrop-filter: blur(20px) saturate(150%);
    box-shadow:
        0 0 40px -12px var(--banner-color, transparent),
        0 12px 32px -16px rgba(0, 0, 0, 0.7),
        inset 0 1px 0 rgba(255, 255, 255, 0.06);
}
.verdict-banner .verdict-eyebrow {
    font-family: 'JetBrains Mono', monospace;
    font-size: 0.7rem;
    letter-spacing: 0.14em;
    text-transform: uppercase;
    color: var(--text-muted);
    margin-bottom: 0.3rem;
}
.verdict-banner .verdict-title {
    font-family: 'Space Grotesk', sans-serif;
    font-size: 2.1rem;
    font-weight: 700;
    color: var(--banner-color, inherit);
    letter-spacing: 0.01em;
    text-shadow: 0 0 24px color-mix(in srgb, var(--banner-color, transparent) 60%, transparent);
}
.verdict-banner .verdict-sub {
    font-family: 'JetBrains Mono', monospace;
    font-size: 0.95rem;
    color: var(--text-muted);
    margin-top: 0.35rem;
}

/* ---------------------------------------------------------------------
   Section headers - terminal-style eyebrow with accent tick
--------------------------------------------------------------------- */
.section-header {
    display: flex;
    align-items: center;
    gap: 0.55rem;
    font-family: 'JetBrains Mono', monospace;
    font-size: 0.85rem;
    font-weight: 600;
    letter-spacing: 0.12em;
    text-transform: uppercase;
    color: var(--text-muted);
    margin: 1.4rem 0 0.6rem 0;
    padding-bottom: 0.4rem;
    border-bottom: 1px solid var(--border-glass);
}
.section-header::before {
    content: "";
    width: 8px;
    height: 8px;
    background: var(--accent);
    box-shadow: 0 0 8px 1px var(--accent);
    transform: rotate(45deg);
    flex-shrink: 0;
}

/* ---------------------------------------------------------------------
   Streamlit native widget overrides
--------------------------------------------------------------------- */
[data-testid="stTextInput"] input {
    font-family: 'JetBrains Mono', monospace !important;
    background: rgba(255, 255, 255, 0.045) !important;
    border: 1px solid var(--border-glass) !important;
    border-radius: 10px !important;
}
[data-testid="stTextInput"] input:focus {
    border-color: var(--accent) !important;
    box-shadow: 0 0 0 1px var(--accent), 0 0 16px -4px var(--accent) !important;
}
[data-testid="stSelectbox"] div[data-baseweb="select"] > div {
    background: rgba(255, 255, 255, 0.045) !important;
    border: 1px solid var(--border-glass) !important;
    border-radius: 10px !important;
}
.stButton button, [data-testid="baseButton-primary"] {
    font-family: 'Space Grotesk', sans-serif !important;
    font-weight: 600 !important;
    letter-spacing: 0.02em;
    border-radius: 10px !important;
    border: 1px solid color-mix(in srgb, var(--accent) 55%, var(--border-glass)) !important;
    background: color-mix(in srgb, var(--accent) 16%, transparent) !important;
    box-shadow: 0 0 16px -6px var(--accent);
}
[data-testid="stSlider"] {
    background: rgba(255, 255, 255, 0.035);
    border: 1px solid var(--border-glass);
    border-radius: 12px;
    padding: 0.6rem 0.9rem 0.9rem;
    backdrop-filter: blur(12px);
    -webkit-backdrop-filter: blur(12px);
}
[data-testid="stSlider"] [data-baseweb="slider"] div[role="slider"] {
    background-color: var(--accent) !important;
    box-shadow: 0 0 10px 1px var(--accent) !important;
}
[data-testid="stSlider"] [data-baseweb="slider"] > div > div {
    background: var(--accent) !important;
}
[data-testid="stExpander"] {
    background: rgba(255, 255, 255, 0.035) !important;
    border: 1px solid var(--border-glass) !important;
    border-radius: 12px !important;
    backdrop-filter: blur(12px);
}
[data-testid="stDataFrame"] {
    font-family: 'JetBrains Mono', monospace !important;
    border-radius: 12px !important;
    overflow: hidden;
    border: 1px solid var(--border-glass) !important;
}
::-webkit-scrollbar { width: 10px; height: 10px; }
::-webkit-scrollbar-track { background: var(--bg-deep); }
::-webkit-scrollbar-thumb { background: var(--border-glass); border-radius: 6px; }
::-webkit-scrollbar-thumb:hover { background: color-mix(in srgb, var(--accent) 40%, var(--border-glass)); }
</style>
"""


def metric_card_html(label: str, value: str, color: str, sub: str = "") -> str:
    sub_html = f'<div class="sub">{sub}</div>' if sub else ""
    return (
        f'<div class="metric-card" style="--card-color:{color}">'
        f'<div class="label">{label}</div>'
        f'<div class="value">{value}</div>'
        f"{sub_html}"
        f"</div>"
    )


def verdict_banner_html(verdict: str, detail: str, color: str) -> str:
    return (
        f'<div class="verdict-banner" style="--banner-color:{color}">'
        f'<div class="verdict-eyebrow">Composite Signal</div>'
        f'<div class="verdict-title">{verdict}</div>'
        f'<div class="verdict-sub">{detail}</div>'
        f"</div>"
    )


def live_badge_html() -> str:
    return '<span class="live-badge"><span class="dot"></span>Live Feed</span>'
