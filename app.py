"""Prob Edge - moving-average signal study with forward price returns (formerly SMA Cross Study).

Research only. No trading. Data: Yahoo Finance via yfinance.
"""
import base64
import html
import io
import os
import re
from datetime import date, datetime
from zoneinfo import ZoneInfo

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import Rectangle
import numpy as np
import pandas as pd
import streamlit as st
import yfinance as yf
import plotly.graph_objects as go
from plotly.subplots import make_subplots

import importlib
import crash_study as cs

# Streamlit Cloud can rerun an updated app.py while keeping an older imported module in memory;
# reload so new helper functions are always available.
cs = importlib.reload(cs)
import crash_timed_ui as ctu
import branding

# ---------------------------------------------------------------- constants
HORIZONS = [("30d", 21), ("90d", 63), ("180d", 126), ("1Y", 252),
            ("3Y", 756), ("5Y", 1260), ("10Y", 2520)]   # trading-day approximations
DD_WINDOW = 1260                                         # max drawdown window: 5Y after the cross
DD_LABEL = "Max DD (5Y)"
H_LABELS = [h[0] for h in HORIZONS]
VALUE_COLS = H_LABELS + [DD_LABEL]

NAVY, BLUE = "#1a1f24", "#2d3740"
GREEN_BG, GREEN_TX = "#e8f5e9", "#00c853"
RED_BG, RED_TX = "#ffebee", "#d32f2f"
ALT_BG, WHITE, GRID, INK, MUTED = "#f4f6f8", "#ffffff", "#dde3e8", "#0f1419", "#5e6b75"
AVG_BG = "#e8ecef"
SOURCE = "Source: Yahoo Finance via yfinance"
EVENT_OPTIONS = ["All", "5", "10", "15", "20", "25", "30", "40", "50"]
APP_NAME = "Prob Edge"
APP_DIR = os.path.dirname(os.path.abspath(__file__))
LOGO_PATH = os.path.join(APP_DIR, "assets", "logo.png")   # drop Joseph's logo here later

# Signals: kind "cross" = fast MA crosses slow MA; "price" = close crosses the slow MA.
# The first three are the MA Cross Study defaults: 50/200, price vs 50, price vs 200.
SIGNALS = {
    "50/200 SMA": {"kind": "cross", "fast": ("sma", 50), "slow": ("sma", 200),
                   "fast_name": "50-day SMA", "slow_name": "200-day SMA", "bull": "Golden", "bear": "Death"},
    "Price crossing 50-day SMA": {"kind": "price", "fast": None, "slow": ("sma", 50),
                  "fast_name": None, "slow_name": "50-day SMA", "bull": "Cross Up", "bear": "Cross Down"},
    "Price crossing 200-day SMA": {"kind": "price", "fast": None, "slow": ("sma", 200),
                  "fast_name": None, "slow_name": "200-day SMA", "bull": "Cross Up", "bear": "Cross Down"},
}
SIGNAL_OPTIONS = list(SIGNALS)
LEGEND_NAMES = {"50-day SMA (≈10-week)": "50-day SMA", "150-day SMA (≈30-week)": "150-day SMA"}
# Direction menu values. "above"/"below" map onto the golden/death cross flags.
DIRECTION_OPTIONS = ["both", "above", "below"]
DIRECTION_TO_CROSS = {"both": "both", "above": "golden", "below": "death"}
DISCLAIMER = "Research only, not investment advice."


def direction_labels(signal: str) -> dict[str, str]:
    """Both / Above / Below labels written for this signal."""
    cfg = SIGNALS[signal]
    if cfg["kind"] == "price":
        line = cfg["slow_name"]
        return {
            "both": "Both",
            "above": f"Above — price crosses above the {line}",
            "below": f"Below — price crosses below the {line}",
        }
    fast, slow = cfg["fast_name"], cfg["slow_name"]
    above_tag = " (golden)" if cfg["bull"] == "Golden" else ""
    below_tag = " (death)" if cfg["bear"] == "Death" else ""
    return {
        "both": "Both",
        "above": f"Above — {fast} crosses above the {slow}{above_tag}",
        "below": f"Below — {fast} crosses below the {slow}{below_tag}",
    }


def format_direction(choice: str) -> str:
    """Selectbox labels follow the Signal widget, which is already in session state."""
    signal = st.session_state.get("ma_signal", SIGNAL_OPTIONS[0])
    return direction_labels(signal).get(choice, str(choice))


HAS_LOGO = os.path.isfile(LOGO_PATH)
st.set_page_config(page_title=APP_NAME, page_icon=LOGO_PATH if HAS_LOGO else "📈", layout="centered",
                   initial_sidebar_state="collapsed")

_logo = ""
_HEADER_LOGO = branding.HEADER_LOGO
if os.path.isfile(_HEADER_LOGO):
    with open(_HEADER_LOGO, "rb") as _f:
        _logo = ('<img class="pe-logo" alt="ProbEdge Weekly logo" src="data:image/png;base64,'
                 + base64.b64encode(_f.read()).decode() + '">')
elif HAS_LOGO:
    with open(LOGO_PATH, "rb") as _f:
        _logo = ('<img alt="Prob Edge logo" src="data:image/png;base64,'
                 + base64.b64encode(_f.read()).decode() + '" style="height:46px;width:auto;border-radius:8px;">')

st.markdown(f"""
<style>
#MainMenu, footer, [data-testid="stToolbar"], [data-testid="stDecoration"],
[data-testid="stStatusWidget"], [data-testid="stHeader"] {{visibility:hidden;height:0;}}
.block-container {{max-width:880px;padding-top:1.2rem;padding-bottom:2rem;}}
html, body, [class*="css"] {{font-family:-apple-system,BlinkMacSystemFont,"Segoe UI",Roboto,Helvetica,Arial,sans-serif;}}
.sma-hero {{background:linear-gradient(135deg,{NAVY},{BLUE});color:#fff;border-radius:10px;
  padding:16px 20px;margin-bottom:14px;display:flex;align-items:center;gap:14px;}}
.sma-hero h1 {{color:#fff;font-size:1.65rem;margin:0;padding:0;font-weight:800;letter-spacing:-0.3px;}}
.sma-hero p {{color:#d6e4f5;margin:4px 0 0 0;font-size:0.9rem;}}
div[data-testid="stForm"] {{border:1px solid {GRID};border-radius:10px;padding:12px 14px;background:{ALT_BG};}}
.st-key-ma_controls {{border:1px solid {GRID} !important;border-radius:10px !important;
  padding:12px 14px 6px !important;background:{ALT_BG} !important;}}
.st-key-ma_generate, .st-key-ma_controls .stButton, .st-key-ma_controls .stButton button {{width:100% !important;}}
.stButton button, .stDownloadButton button, div[data-testid="stFormSubmitButton"] button {{
  background:{BLUE};color:#fff;border:0;border-radius:8px;font-weight:700;width:100%;}}
.stButton button:hover, .stDownloadButton button:hover, div[data-testid="stFormSubmitButton"] button:hover
  {{background:{NAVY};color:#fff;}}
.pe-stats {{border:1px solid {GRID};border-radius:10px;background:#fff;margin:0.6rem 0 0.8rem;overflow:hidden;}}
.pe-stats .hd {{display:flex;justify-content:space-between;align-items:baseline;flex-wrap:wrap;gap:4px;
  padding:10px 14px;border-bottom:1px solid {GRID};background:{ALT_BG};}}
.pe-stats .hd b {{color:{NAVY};font-size:15px;font-weight:800;}}
.pe-stats .hd span {{color:{MUTED};font-size:12px;}}
.pe-grid {{display:grid;grid-template-columns:repeat(5,1fr);}}
.pe-tile {{padding:11px 12px;border-right:1px solid {GRID};border-bottom:1px solid {GRID};min-width:0;}}
.pe-tile .k {{color:{MUTED};font-size:11px;font-weight:600;text-transform:uppercase;letter-spacing:0.4px;line-height:1.25;}}
.pe-tile .v {{color:{NAVY};font-size:24px;font-weight:800;line-height:1.2;margin-top:3px;font-variant-numeric:tabular-nums;}}
.pe-tile .s {{color:{MUTED};font-size:11.5px;margin-top:2px;}}
.pe-tile .v.pos {{color:{GREEN_TX};}} .pe-tile .v.neg {{color:{RED_TX};}}
@media (max-width: 640px) {{ .pe-grid {{grid-template-columns:repeat(2,1fr);}} .pe-tile .v {{font-size:21px;}} }}
</style>
<div class="sma-hero pe-brand">{_logo}<div class="pe-brand-txt"><h1>Prob Edge</h1>
<p>Moving-average signal study & crash dip-buy study: what happened next</p></div></div>
""", unsafe_allow_html=True)

st.markdown("<style>" + (
    '\n/* ---------- Prob Edge: mobile / touch / landscape layer ---------- */\n.sma-hero.pe-brand{flex-d'
    'irection:column;justify-content:center;text-align:center;gap:10px;padding:18px 20px 16px;}\n.sma-her'
    'o.pe-brand img.pe-logo{width:min(230px,62vw);height:auto!important;border-radius:14px;\n  box-shadow'
    ':0 6px 22px rgba(0,0,0,.28);border:1px solid rgba(255,255,255,.35);display:block;}\n\n.block-contain'
    'er{padding-left:max(1rem,env(safe-area-inset-left))!important;padding-right:max(1rem,env(safe-area-i'
    'nset-right))!important;}\ninput,textarea,select,[data-baseweb="select"] input{font-size:16px!importa'
    'nt;}\ndiv[data-baseweb="input"],div[data-baseweb="base-input"],div[data-baseweb="select"]>div{min-he'
    'ight:44px;}\n.stButton button,.stDownloadButton button,div[data-testid="stFormSubmitButton"] button{'
    'min-height:44px;}\nbutton[data-testid^="stBaseButton-pills"],button[data-testid^="stBaseButton-segme'
    'nted"]{min-height:44px;font-size:15px;}\n[data-testid="stExpander"] summary{min-height:44px;}\ndiv[d'
    'ata-testid="stSlider"] [role="slider"]{width:22px;height:22px;}\ndiv[data-testid="stSegmentedControl'
    '"] button{min-height:44px;font-weight:700;}\niframe[title="st.iframe"], div[data-testid="stElementCo'
    'ntainer"]:has(iframe[title="st.iframe"]){display:none!important;height:0!important;}\n.pe-mode-note{'
    'color:#5e6b75;font-size:12.5px;margin:2px 0 8px;}\n.pe-tile .v.pos{color:#00c853;} .pe-tile .v.neg{c'
    'olor:#a02323;}\n.cd-grid{display:grid;grid-template-columns:repeat(4,1fr);}\n.cd-flag{display:inline'
    '-block;font-size:10.5px;font-weight:800;padding:1px 7px;border-radius:9px;letter-spacing:.3px;}\n.cd'
    '-flag.on{background:#e8f5e9;color:#00c853;} .cd-flag.off{background:#fde9c8;color:#8a5a00;}\n.cd-cmp'
    '{width:100%;border-collapse:collapse;font-size:14px;font-variant-numeric:tabular-nums;}\n.cd-cmp th{'
    'background:#2d3740;color:#fff;text-align:right;padding:8px 10px;font-weight:700;}\n.cd-cmp th:first-'
    'child,.cd-cmp td:first-child{text-align:left;}\n.cd-cmp td{padding:7px 10px;text-align:right;border-'
    'bottom:1px solid #dde3e8;}\n.cd-cmp tr:nth-child(even) td{background:#f4f6f8;}\n.cd-cmp td.win{font-'
    'weight:800;color:#00c853;}\n.pe-scroll{overflow-x:auto;-webkit-overflow-scrolling:touch;}\n.st-key-c'
    'd_charts [data-testid="stHorizontalBlock"]{flex-direction:column;gap:.6rem;}\n.st-key-cd_charts [dat'
    'a-testid="stColumn"]{width:100%!important;min-width:100%!important;flex:1 1 100%!important;}\n@media'
    ' (max-width:768px){\n  .block-container{padding-top:max(.6rem,env(safe-area-inset-top))!important;pa'
    'dding-bottom:1.5rem!important;\n    padding-left:max(.7rem,env(safe-area-inset-left))!important;padd'
    'ing-right:max(.7rem,env(safe-area-inset-right))!important;}\n  .sma-hero{padding:10px 12px;margin-bo'
    'ttom:8px;gap:10px;border-radius:9px;}\n  .sma-hero h1{font-size:1.3rem;} .sma-hero p{font-size:.78re'
    'm;margin-top:2px;}\n  .sma-hero img{height:34px!important;}\n  .sma-hero.pe-brand img.pe-logo{height'
    ':auto!important;width:min(170px,48vw);}\n  .sma-hero.pe-brand{padding:12px 12px 10px;gap:8px;}\n  .p'
    'e-grid,.cd-grid{grid-template-columns:repeat(2,1fr);}\n  .pe-tile{padding:9px 10px;} .pe-tile .v{fon'
    't-size:20px;} .pe-tile .k{font-size:10.5px;}\n  /* keep paired form controls side by side on a phone'
    ' instead of one tall stack */\n  div[data-testid="stForm"] div[data-testid="stHorizontalBlock"],\n  '
    '.st-key-ma_controls div[data-testid="stHorizontalBlock"],\n  .st-key-cd_controls div[data-testid="st'
    'HorizontalBlock"],\n  .st-key-ma_dca_controls div[data-testid="stHorizontalBlock"]{flex-wrap:wrap;ga'
    'p:.5rem;}\n  div[data-testid="stForm"] [data-testid="stColumn"],\n  .st-key-ma_controls [data-testid'
    '="stColumn"],\n  .st-key-cd_controls [data-testid="stColumn"],\n  .st-key-ma_dca_controls [data-test'
    'id="stColumn"]{min-width:calc(50% - .5rem)!important;flex:1 1 calc(50% - .5rem)!important;width:auto'
    '!important;}\n  .cd-cmp{font-size:13px;} .cd-cmp th,.cd-cmp td{padding:6px 7px;}\n}\n@media (max-wid'
    'th:420px){ .pe-tile .v{font-size:18px;} .pe-tile .s{font-size:10.5px;} }\n/* landscape phone (iPhone'
    ' 844x390 / 932x430 and similar): compact, charts side by side */\n@media (orientation:landscape) and'
    ' (max-height:500px), (min-width:640px) and (max-width:932px) and (max-height:500px){\n  .block-conta'
    'iner{max-width:none!important;padding-top:.4rem!important;padding-bottom:1rem!important;\n    paddin'
    'g-left:max(.9rem,env(safe-area-inset-left))!important;padding-right:max(.9rem,env(safe-area-inset-ri'
    'ght))!important;}\n  .sma-hero{padding:6px 12px;margin-bottom:6px;} .sma-hero h1{font-size:1.05rem;}'
    ' .sma-hero p{display:none;}\n  .sma-hero img{height:28px!important;}\n  .sma-hero.pe-brand{flex-dire'
    'ction:row;gap:14px;padding:6px 14px;text-align:left;}\n  .sma-hero.pe-brand img.pe-logo{height:auto!'
    'important;width:64px;border-radius:8px;}\n  .sma-hero.pe-brand p{display:block;}\n  .pe-grid,.cd-gri'
    'd{grid-template-columns:repeat(4,1fr);}\n  .pe-tile{padding:7px 9px;} .pe-tile .v{font-size:17px;} .'
    'pe-tile .k{font-size:10px;} .pe-tile .s{font-size:10px;}\n  .st-key-cd_charts [data-testid="stHorizo'
    'ntalBlock"]{flex-direction:row;}\n  .st-key-cd_controls{display:grid!important;grid-template-columns'
    ':1fr 1fr;column-gap:1rem;row-gap:.4rem;}\n  .st-key-cd_controls>div{min-width:0;}\n  .st-key-cd_pres'
    'et,.st-key-cd_controls>[data-testid="stHorizontalBlock"]{grid-column:1/-1;}\n  .st-key-cd_charts [da'
    'ta-testid="stColumn"]{width:calc(50% - .3rem)!important;min-width:0!important;flex:1 1 0!important;}'
    '\n}\n'
) + "</style>", unsafe_allow_html=True)


# ---------------------------------------------------------------- VIX regime filter
@st.cache_data(ttl=3600, show_spinner=False)
def load_vix_regime_inputs():
    """Recent VIX and SPY closes for the live regime panel. 1-hour cache."""
    def _close(ticker, period):
        df = yf.download(ticker, period=period, progress=False, auto_adjust=False)
        if df is None or df.empty:
            raise ValueError("no data")
        col = df["Close"]
        series = col.squeeze()
        if isinstance(series, pd.DataFrame):
            series = series.iloc[:, 0]
        series = series.dropna()
        if series.empty:
            raise ValueError("no data")
        return series

    return _close("^VIX", "1y"), _close("SPY", "2y")


def classify_vix_regime(vix: pd.Series, spy: pd.Series) -> dict:
    """Absolute band + 20-day relative + 5-day spike. Research labels only."""
    vix_now = float(vix.iloc[-1])
    vix_ma20 = float(vix.rolling(20).mean().iloc[-1])
    vix_5ago = float(vix.iloc[-6]) if len(vix) > 6 else vix_now
    chg5 = (vix_now / vix_5ago - 1.0) if vix_5ago else 0.0
    vs_ma = (vix_now / vix_ma20 - 1.0) if vix_ma20 else 0.0
    spike = chg5 > 0.25
    daily = vix_now / 16.0

    if vix_now < 16:
        band = "Calm"
    elif vix_now <= 22:
        band = "Normal"
    elif vix_now <= 28:
        band = "Elevated"
    else:
        band = "High"

    expanding = vix_now > vix_ma20
    if spike:
        action = "Stand aside"
        detail = "No new short premium — VIX spiked"
    elif vix_now > 28:
        action = "Stand aside"
        detail = "No new short premium — high-vol regime"
    elif vix_now > 22 and expanding:
        action = "Stand aside"
        detail = "Elevated and still above its 20-day average"
    elif vix_now > 22:
        action = "Half size"
        detail = "Elevated, but VIX is at or below its 20-day average"
    elif vix_now >= 16 and expanding:
        action = "Half size"
        detail = "Normal level, but VIX is above its 20-day average"
    elif vix_now >= 16:
        action = "Normal size"
        detail = "Normal band and VIX is at or below its 20-day average"
    else:
        action = "Selective"
        detail = "Premium is thin — smaller size or skip"

    spy_now = float(spy.iloc[-1])
    spy_sma = float(spy.rolling(200).mean().iloc[-1])
    spy_gap = spy_now / spy_sma - 1.0
    trend = "Bull" if spy_gap > 0.005 else ("Bear" if spy_gap < -0.005 else "Neutral")

    if band == "Calm":
        note = (f"Premium is thin. Expected daily move ~{daily:.1f}%. "
                "Single-day moves under ~1% are ordinary noise.")
    elif band == "Normal":
        note = (f"Balanced level. Expected daily move ~{daily:.1f}%. "
                "A 0.3–0.5% credit on capital used is a reasonable target.")
    elif band == "Elevated":
        note = (f"Premium is richer. Expected daily move ~{daily:.1f}%. "
                "Larger daily swings are normal, not a reason to add.")
    else:
        note = (f"High-vol regime. Expected daily move ~{daily:.1f}%. "
                "The larger credit is payment for tail risk.")
    if spike:
        note = (f"VIX is up {chg5 * 100:.0f}% over 5 sessions. "
                "A volatility spike makes the option you already sold more expensive. "
                "Do not open new short premium until VIX stops rising.")
    elif expanding:
        note += (f" VIX {vix_now:.1f} is above its 20-day average of {vix_ma20:.1f}, "
                 "so volatility is expanding and size steps down one notch.")
    else:
        note += (f" VIX {vix_now:.1f} is at or below its 20-day average of {vix_ma20:.1f}, "
                 "so volatility is not expanding.")
    if trend == "Bear":
        note += " SPY is below its 200-day SMA — the trend is not supportive for new short puts."

    return {
        "asof": vix.index[-1],
        "vix": vix_now,
        "vix_ma20": vix_ma20,
        "band": band,
        "action": action,
        "detail": detail,
        "daily": daily,
        "chg5": chg5,
        "vs_ma": vs_ma,
        "expanding": expanding,
        "spike": spike,
        "trend": trend,
        "spy_gap": spy_gap,
        "note": note,
    }


def render_vix_regime():
    """Live VIX regime panel. Sits under the header on every study."""
    try:
        vix, spy = load_vix_regime_inputs()
        if len(vix) < 21 or len(spy) < 200:
            st.caption("VIX regime needs more history.")
            return
        r = classify_vix_regime(vix, spy)
    except Exception:
        st.caption("VIX regime data is temporarily unavailable.")
        return

    asof = pd.Timestamp(r["asof"]).strftime("%b %d, %Y")
    action_bg = {
        "Normal size": GREEN_BG,
        "Selective": "#fff8e1",
        "Half size": "#fff3e0",
        "Stand aside": RED_BG,
    }.get(r["action"], ALT_BG)
    action_fg = {
        "Normal size": GREEN_TX,
        "Selective": "#8a5a00",
        "Half size": "#e65100",
        "Stand aside": RED_TX,
    }.get(r["action"], INK)
    rel = "above" if r["expanding"] else "at or below"
    trend_bit = f"{r['trend']} · SPY {r['spy_gap'] * 100:+.1f}% vs 200-day"

    st.markdown(
        f"""
<div class="pe-stats">
  <div class="hd"><b>VIX regime filter</b><span>VIX close {html.escape(asof)} · research only</span></div>
  <div class="pe-grid" style="grid-template-columns:repeat(4,1fr)">
    <div class="pe-tile"><div class="k">VIX</div><div class="v">{r['vix']:.1f}</div><div class="s">index level</div></div>
    <div class="pe-tile"><div class="k">Regime</div><div class="v">{html.escape(r['band'])}</div><div class="s">{r['chg5'] * 100:+.0f}% / 5 sessions</div></div>
    <div class="pe-tile"><div class="k">20-day avg</div><div class="v">{r['vix_ma20']:.1f}</div><div class="s">{rel} · {r['vs_ma'] * 100:+.0f}%</div></div>
    <div class="pe-tile"><div class="k">Daily move</div><div class="v">{r['daily']:.2f}%</div><div class="s">VIX ÷ 16</div></div>
  </div>
  <div style="padding:12px 14px;background:{action_bg};color:{action_fg};font-weight:800;font-size:15px;">
    {html.escape(r['action'])}
    <span style="font-weight:600;font-size:13px;"> — {html.escape(r['detail'])}</span>
  </div>
  <div style="padding:10px 14px 12px;color:{INK};font-size:14px;line-height:1.45;">
    {html.escape(r['note'])}
    <div style="margin-top:6px;color:{MUTED};font-size:12.5px;">{html.escape(trend_bit)}</div>
  </div>
</div>
""",
        unsafe_allow_html=True,
    )
    with st.expander("How this filter decides size"):
        st.markdown(
            """
- **Calm** (VIX under 16): premium is thin. Be selective or size smaller.
- **Normal** (16 to 22) and VIX at or below its 20-day average: normal size. A 0.3–0.5% credit on capital used is the target.
- **Normal but above the 20-day average:** half size. Volatility is expanding.
- **Elevated** (22 to 28) and at or below the 20-day average: half size.
- **Elevated and still above the 20-day average:** stand aside.
- **High** (VIX over 28), or a **spike** (VIX up more than 25% in 5 sessions): no new short premium.
- The 20-day average is the expansion check. Above it, step down one size. A spike or VIX over 28 still means stand aside either way.
- Trend line is SPY versus its 200-day average. A bear trend is another reason to skip new short puts.
            """
        )


branding.inject_icons()

render_vix_regime()

MODES = ["MA Cross Study", "Crash Dip-Buy Study"]
mode = st.segmented_control("Study", MODES, default=MODES[0], key="mode", label_visibility="collapsed", width="stretch") or MODES[0]


# ---------------------------------------------------------------- data
@st.cache_data(ttl=86400, show_spinner=False)
def load_prices(ticker: str) -> pd.Series:
    df = yf.download(ticker, start="2000-01-01", progress=False, auto_adjust=False)
    if df is None or df.empty or "Close" not in df.columns.get_level_values(0):
        raise ValueError("no data")  # raise so a failed download is not cached
    prices = df["Close"].squeeze()
    if isinstance(prices, pd.DataFrame):
        prices = prices.iloc[:, 0]
    prices = prices.dropna()
    if prices.empty:
        raise ValueError("no data")
    return prices


def moving_average(prices: pd.Series, spec) -> pd.Series:
    kind, n = spec
    if kind == "ema":
        return prices.ewm(span=n, adjust=False, min_periods=n).mean()
    return prices.rolling(n).mean()


def signal_lines(prices: pd.Series, signal: str):
    """(fast line or None, slow line) for the chosen signal."""
    cfg = SIGNALS[signal]
    fast = moving_average(prices, cfg["fast"]) if cfg["fast"] else None
    return fast, moving_average(prices, cfg["slow"])


def compute_events(prices: pd.Series, cross_type: str, top_n, signal: str = "50/200 SMA") -> pd.DataFrame:
    """Most recent bullish/bearish signals with forward returns and max drawdown.

    top_n=None shows every signal found. cross_type is "both", "golden" (above), or "death" (below).
    The fast line, or the close when the signal is a price cross, crosses the slow line.
    Flags come from crash_study.cross_flags so the table and the DCA view share one rule.
    """
    cfg = SIGNALS[signal]
    fast, slow = signal_lines(prices, signal)
    bull, bear = cs.cross_flags(prices, fast, slow, cfg["kind"])
    dates, types = [], []
    if cross_type in ("golden", "both"):
        dates += list(bull.index[bull]); types += [cfg["bull"]] * int(bull.sum())
    if cross_type in ("death", "both"):
        dates += list(bear.index[bear]); types += [cfg["bear"]] * int(bear.sum())
    events = pd.DataFrame({"Date": dates, "Type": types}).sort_values("Date", ascending=False)
    if top_n is not None:
        events = events.head(int(top_n)).reset_index(drop=True)

    rows = []
    for _, ev in events.iterrows():
        future = prices.loc[prices.index >= ev["Date"]]
        if len(future) < 2:
            continue
        start = float(future.iloc[0])
        rec = {"Date": ev["Date"], "Type": ev["Type"]}
        for lab, h in HORIZONS:
            rec[lab] = (float(future.iloc[h]) / start - 1) * 100 if len(future) > h else np.nan
        path = future.iloc[1:DD_WINDOW + 1].astype(float)
        peak = np.maximum(start, path.cummax())
        rec[DD_LABEL] = float(((path / peak - 1) * 100).min()) if len(path) else np.nan
        rows.append(rec)
    return pd.DataFrame(rows)


def summarize(res: pd.DataFrame, trimmed: bool) -> list[tuple[str, dict]]:
    """Summary rows: Average, Trimmed Average (drop highest + lowest per column), % Positive."""
    def avg(s):
        s = s.dropna()
        return s.mean() if len(s) else np.nan

    def trim(s):
        s = s.dropna().sort_values()
        return s.iloc[1:-1].mean() if len(s) >= 3 else np.nan

    def pos(s):
        s = s.dropna()
        return (s > 0).mean() * 100 if len(s) else np.nan

    out = [("Average", {c: avg(res[c]) for c in VALUE_COLS})]
    if trimmed:
        out.append(("Trimmed Avg", {c: trim(res[c]) for c in VALUE_COLS}))
    out.append(("% Positive", {c: (pos(res[c]) if c != DD_LABEL else np.nan) for c in VALUE_COLS}))
    return out


# ---------------------------------------------------------------- table model
def pct(v, signed=False) -> str:
    if pd.isna(v):
        return "–"
    return f"{v:+,.1f}%" if signed else f"{v:,.1f}%"


def cell_style(col: str, v):
    """(fill, text colour) for a return cell."""
    if pd.isna(v):
        return None, MUTED
    if col == DD_LABEL:
        return (RED_BG, RED_TX) if v < -10 else (None, INK)
    if v > 0:
        return GREEN_BG, GREEN_TX
    if v < 0:
        return RED_BG, RED_TX
    return None, INK


def build_model(res: pd.DataFrame, trimmed: bool):
    """Shared by the on-screen HTML table and the PNG: header, body rows, summary rows."""
    header = ["Date", "Type"] + VALUE_COLS
    body = []
    for i, r in res.iterrows():
        cells = [{"t": r["Date"].strftime("%m/%d/%Y"), "fill": None, "fg": INK},
                 {"t": r["Type"], "fill": None, "fg": INK}]
        for c in VALUE_COLS:
            fill, fg = cell_style(c, r[c])
            cells.append({"t": pct(r[c]), "fill": fill, "fg": fg})
        body.append(cells)
    summary = []
    for name, vals in summarize(res, trimmed):
        cells = [{"t": name, "fill": AVG_BG, "fg": NAVY}, {"t": "", "fill": AVG_BG, "fg": NAVY}]
        for c in VALUE_COLS:
            v = vals[c]
            if name == "% Positive":
                cells.append({"t": "–" if pd.isna(v) else f"{v:.0f}%", "fill": AVG_BG, "fg": NAVY})
            else:
                fill, fg = cell_style(c, v)
                cells.append({"t": pct(v), "fill": fill or AVG_BG, "fg": fg})
        summary.append(cells)
    return header, body, summary


def footer_text(data_through: str, run_date: str) -> str:
    return (f"{APP_NAME}  |  {SOURCE}  |  Price returns, trading-day horizons (21/63/126/252/756/1260/2520), no dividends  |  "
            f"Data through {data_through}, run {run_date}  |  {DISCLAIMER}")


def build_html(header, body, summary, title, foot) -> str:
    font = 'font-family:-apple-system,BlinkMacSystemFont,"Segoe UI",Roboto,Helvetica,Arial,sans-serif;'
    pin = {0: "left:0;", 1: "left:92px;"}

    def td(c, ci, bg, tag="td", bold=False, fg=None):
        st_ = (f"padding:7px 9px;text-align:{'left' if ci < 2 else 'right'};white-space:nowrap;"
               f"border-bottom:1px solid {GRID};font-variant-numeric:tabular-nums;")
        st_ += f"background:{bg};color:{fg};"
        if bold:
            st_ += "font-weight:700;"
        if ci < 2:
            st_ += f"position:sticky;{pin[ci]}z-index:{3 if tag == 'th' else 1};"
        return f'<{tag} style="{st_}">{html.escape(c)}</{tag}>'

    head = "<tr>" + "".join(td(h, i, BLUE, "th", True, "#fff") for i, h in enumerate(header)) + "</tr>"
    rows = []
    for ri, cells in enumerate(body):
        zebra = ALT_BG if ri % 2 else WHITE
        rows.append("<tr>" + "".join(
            td(c["t"], ci, c["fill"] or zebra, fg=c["fg"], bold=(c["fill"] is not None and ci >= 2))
            for ci, c in enumerate(cells)) + "</tr>")
    for cells in summary:
        rows.append("<tr>" + "".join(
            td(c["t"], ci, c["fill"], bold=True, fg=c["fg"]) for ci, c in enumerate(cells)) + "</tr>")
    return (
        f'<div style="{font}margin:0.4rem 0;border:1px solid {GRID};border-radius:8px;overflow:hidden;background:#fff;">'
        f'<div style="padding:10px 12px;font-weight:800;color:{NAVY};font-size:15px;">{html.escape(title)}</div>'
        '<div style="overflow-x:auto;-webkit-overflow-scrolling:touch;">'
        f'<table style="border-collapse:separate;border-spacing:0;font-size:14px;width:100%;">'
        f"<thead>{head}</thead><tbody>{str.join(str(), rows)}</tbody></table></div>"
        f'<div style="padding:8px 12px;font-size:11px;color:{MUTED};line-height:1.4;">{html.escape(foot)}</div></div>'
    )


@st.cache_data(show_spinner=False, max_entries=20)
def render_png(res: pd.DataFrame, trimmed: bool, title: str, foot: str) -> bytes:
    """High-resolution, share-ready image of the same table (260 dpi)."""
    header, body, summary = build_model(res, trimmed)
    rows = body + summary
    widths = [1.25, 0.95] + [0.95] * len(VALUE_COLS)
    widths[-1] = 1.2
    rh, hh, title_h, foot_h = 0.36, 0.42, 0.85, 0.7
    W = sum(widths)
    H = title_h + hh + rh * len(rows) + foot_h
    plt.rcParams["font.family"] = "sans-serif"
    plt.rcParams["font.sans-serif"] = ["Helvetica", "Arial", "Liberation Sans", "Inter", "DejaVu Sans"]
    fig = plt.figure(figsize=(W, H), dpi=260)
    ax = fig.add_axes([0, 0, 1, 1]); ax.set_xlim(0, W); ax.set_ylim(H, 0); ax.axis("off")
    fig.patch.set_facecolor("white")

    ax.text(0.2, 0.34, title, fontsize=15, fontweight="bold", color=NAVY, va="center")
    ax.text(0.2, 0.64, "Forward price returns after each signal  |  green = gain, red = loss",
            fontsize=8.5, color=MUTED, va="center")
    xs = np.concatenate([[0], np.cumsum(widths)])
    y = title_h
    ax.add_patch(Rectangle((0, y), W, hh, color=BLUE, lw=0))
    for i, h in enumerate(header):
        ha = "left" if i < 2 else "right"
        x = xs[i] + 0.12 if i < 2 else xs[i + 1] - 0.12
        ax.text(x, y + hh / 2, h, color="white", fontweight="bold", fontsize=10, ha=ha, va="center")
    y += hh
    for ri, cells in enumerate(rows):
        is_sum = ri >= len(body)
        if is_sum and ri == len(body):
            ax.plot([0, W], [y, y], color=NAVY, lw=1.4)
        zebra = ALT_BG if ri % 2 else WHITE
        for ci, c in enumerate(cells):
            bg = c["fill"] or zebra
            ax.add_patch(Rectangle((xs[ci], y), widths[ci], rh, facecolor=bg, edgecolor="none", lw=0))
            ha = "left" if ci < 2 else "right"
            x = xs[ci] + 0.12 if ci < 2 else xs[ci + 1] - 0.12
            bold = is_sum or (c["fill"] is not None and ci >= 2)
            ax.text(x, y + rh / 2, c["t"], color=c["fg"], fontsize=9.5, ha=ha, va="center",
                    fontweight="bold" if bold else "normal")
        ax.plot([0, W], [y + rh, y + rh], color=GRID, lw=0.5)
        y += rh
    ax.plot([0, W], [y, y], color=NAVY, lw=1.2)
    parts = foot.split("  |  ")
    ax.text(0.2, y + 0.2, "  |  ".join(parts[:3]), fontsize=7.2, color=MUTED, va="center")
    ax.text(0.2, y + 0.42, "  |  ".join(parts[3:]), fontsize=7.2, color=MUTED, va="center")
    buf = io.BytesIO()
    fig.savefig(buf, format="png", dpi=260, facecolor="white")
    plt.close(fig)
    return buf.getvalue()


# ---------------------------------------------------------------- signal stats
def _cls(v) -> str:
    return "" if pd.isna(v) else ("pos" if v > 0 else ("neg" if v < 0 else ""))


def stats_html(res: pd.DataFrame, signal: str, ticker: str, last_price_date: pd.Timestamp) -> str:
    cfg = SIGNALS[signal]
    n = len(res)

    def win(col):
        x = res[col].dropna()
        return (x > 0).mean() * 100 if len(x) else np.nan, len(x)

    def med(col):
        x = res[col].dropna()
        return x.median() if len(x) else np.nan

    y1 = res["1Y"].dropna()
    avg1 = y1.mean() if len(y1) else np.nan
    ys = y1.sort_values()
    trim1 = ys.iloc[1:-1].mean() if len(ys) >= 3 else np.nan
    best = res.loc[y1.idxmax()] if len(y1) else None
    worst = res.loc[y1.idxmin()] if len(y1) else None
    dd = res[DD_LABEL].dropna()
    avg_dd = dd.mean() if len(dd) else np.nan
    last = res.iloc[0]
    days_since = (pd.Timestamp(last_price_date).normalize() - pd.Timestamp(last["Date"]).normalize()).days

    def tile(k, v, sub="", cls=""):
        return (f'<div class="pe-tile"><div class="k">{html.escape(k)}</div>'
                f'<div class="v {cls}">{html.escape(v)}</div>'
                + (f'<div class="s">{html.escape(sub)}</div>' if sub else "") + "</div>")

    def bw(row):
        return "–" if row is None else pct(row["1Y"], signed=True)

    def bw_sub(row):
        return "no completed 1Y yet" if row is None else f"{row['Date'].strftime('%m/%d/%Y')} · {row['Type']}"

    w90, n90 = win("90d")
    w1, n1 = win("1Y")
    m90, m1 = med("90d"), med("1Y")
    tiles = [
        tile("Signals", f"{n}", f"{ticker} · {cross_summary(res, cfg)}"),
        tile("Win rate 90d", "–" if pd.isna(w90) else f"{w90:.0f}%", f"% positive, {n90} completed"),
        tile("Median 90d", pct(m90, True), "", _cls(m90)),
        tile("Win rate 1Y", "–" if pd.isna(w1) else f"{w1:.0f}%", f"% positive, {n1} completed"),
        tile("Median 1Y", pct(m1, True), "", _cls(m1)),
        tile("Average 1Y", pct(avg1, True), "Trimmed " + pct(trim1, True), _cls(avg1)),
        tile("Best signal (1Y)", bw(best), bw_sub(best), _cls(best["1Y"]) if best is not None else ""),
        tile("Worst signal (1Y)", bw(worst), bw_sub(worst), _cls(worst["1Y"]) if worst is not None else ""),
        tile("Avg max drawdown", pct(avg_dd, True), "within 5Y of signal", _cls(avg_dd)),
        tile("Last signal", f"{days_since:,} day{'s' if days_since != 1 else ''} ago" if days_since else "Today",
             f"{last['Date'].strftime('%m/%d/%Y')} · {last['Type']}"),
    ]
    # 10 tiles -> 4/3/3 on desktop is uneven; use 5 columns x 2 rows on desktop, 2 on phone via css? keep 4 -> uneven.
    return (f'<div class="pe-stats"><div class="hd"><b>Signal Stats</b>'
            f'<span>{html.escape(signal)} · {html.escape(ticker)}</span></div>'
            f'<div class="pe-grid">{str.join(str(), tiles)}</div></div>')


def cross_summary(res: pd.DataFrame, cfg) -> str:
    b = int((res["Type"] == cfg["bull"]).sum())
    d = int((res["Type"] == cfg["bear"]).sum())
    return f"{b} {cfg['bull'].lower()} · {d} {cfg['bear'].lower()}"


# ---------------------------------------------------------------- chart
def build_chart(prices: pd.Series, res: pd.DataFrame, signal: str, ticker: str, log: bool) -> go.Figure:
    cfg = SIGNALS[signal]
    fast, slow = signal_lines(prices, signal)
    fig = go.Figure()
    # Draw order: long MA (thickest) -> short MA -> price -> markers on top.
    slow_name = LEGEND_NAMES.get(cfg["slow_name"], cfg["slow_name"])
    fig.add_trace(go.Scatter(x=slow.index, y=slow.values, name=slow_name, mode="lines", legendrank=300,
                             line=dict(color="#F59E0B", width=3.2),
                             hovertemplate="$%{y:,.2f}<extra>" + slow_name + "</extra>"))
    if fast is not None:
        fast_name = LEGEND_NAMES.get(cfg["fast_name"], cfg["fast_name"])
        fig.add_trace(go.Scatter(x=fast.index, y=fast.values, name=fast_name, mode="lines", legendrank=200,
                                 line=dict(color="#2d3740", width=2.2),
                                 hovertemplate="$%{y:,.2f}<extra>" + fast_name + "</extra>"))
    fig.add_trace(go.Scatter(x=prices.index, y=prices.values, name="Price", mode="lines", opacity=0.8, legendrank=100,
                             line=dict(color="#334155", width=1.2),
                             hovertemplate="%{x|%m/%d/%Y}<br>$%{y:,.2f}<extra>Price</extra>"))
    for label, sym, color in ((cfg["bull"], "triangle-up", "#00c853"),
                              (cfg["bear"], "triangle-down", "#DC2626")):
        ev = res[res["Type"] == label]
        if ev.empty:
            continue
        px = prices.reindex(ev["Date"]).astype(float)
        fig.add_trace(go.Scatter(
            x=ev["Date"], y=px.values, mode="markers", name=f"{label} ({len(ev)})",
            legendrank=400 if label == cfg["bull"] else 500,
            marker=dict(symbol=sym, size=14, color=color, line=dict(color="white", width=1.6)),
            customdata=np.stack([px.values, ev["90d"].values, ev["1Y"].values], axis=-1),
            hovertemplate=(f"<b>{label}</b> %{{x|%m/%d/%Y}}<br>Close $%{{customdata[0]:,.2f}}"
                           "<br>90d: %{customdata[1]:+,.1f}%<br>1Y: %{customdata[2]:+,.1f}%<extra></extra>")))
    end = prices.index[-1]
    buttons = [dict(count=1, label="1Y", step="year", stepmode="backward"),
               dict(count=5, label="5Y", step="year", stepmode="backward"),
               dict(count=10, label="10Y", step="year", stepmode="backward"),
               dict(step="all", label="Max")]
    axis_font = dict(size=11, color=MUTED)
    fig.update_layout(
        template="plotly_white", height=470, margin=dict(l=6, r=6, t=40, b=64),
        font=dict(family='-apple-system,BlinkMacSystemFont,"Segoe UI",Roboto,Helvetica,Arial,sans-serif',
                  size=12, color=INK),
        title=dict(text=f"<b>{ticker}</b>  ·  {signal}", x=0.0, xanchor="left", y=0.99, yanchor="top",
                   font=dict(size=15, color=NAVY), xref="paper", yref="container"),
        legend=dict(orientation="h", yanchor="top", y=-0.07, x=0, xanchor="left", font=dict(size=10.5),
                    bgcolor="rgba(0,0,0,0)", itemsizing="constant"),
        hovermode="closest", dragmode="pan",
        xaxis=dict(domain=[0, 1], rangeselector=dict(
                       buttons=buttons, x=1, xanchor="right", y=1.0, yanchor="bottom",
                       bgcolor="#eef2f7", activecolor="#c9d8ea", bordercolor=GRID, borderwidth=1,
                       font=dict(size=11, color=NAVY)),
                   range=[prices.index[0], end], showgrid=False, rangeslider=dict(visible=False), type="date",
                   tickfont=axis_font),
        yaxis=dict(type="log" if log else "linear", gridcolor="#e6ebf1", tickprefix="$",
                   tickformat=",.0f" if prices.max() >= 10 else ",.2f", tickfont=axis_font),
        paper_bgcolor="white", plot_bgcolor="white",
    )
    return fig


# ---------------------------------------------------------------- controls
def render_ma_study():
    # Not a form: the Signal choice has to rerun so Direction labels can name that signal.
    with st.container(border=True, key="ma_controls"):
        c1, c2 = st.columns([1, 2])
        ticker = c1.text_input("Ticker", value="TSLA").upper().strip()
        signal = c2.selectbox(
            "Signal", SIGNAL_OPTIONS, index=0, key="ma_signal",
            help="50/200 SMA is the 50-day average crossing the 200-day average. "
                 "Price crossing an SMA is the daily close crossing that average.")
        labels = direction_labels(signal)
        c3, c4 = st.columns([1.45, 1])
        cross_type = c3.selectbox(
            "Direction", DIRECTION_OPTIONS, format_func=format_direction, key="ma_direction",
            help=f"{labels['above']}. {labels['below']}.")
        events_choice = c4.selectbox("Signals shown (most recent)", EVENT_OPTIONS, index=0)
        submitted = st.button("Generate study", key="ma_generate")
    t1, t2 = st.columns(2)
    trimmed = t1.toggle("Show Trimmed Average rows", value=True,
                        help="Drops the highest and lowest value in each horizon before averaging.")
    log_scale = t2.toggle("Log-scale price chart", value=False)

    if submitted:
        st.session_state.pop("result", None)
        if not re.fullmatch(r"[A-Z0-9.\-^=]{1,15}", ticker or ""):
            st.error("That doesn't look like a ticker. Try something like TSLA.")
        else:
            top_n = None if events_choice == "All" else int(events_choice)
            with st.spinner("Fetching data and calculating…"):
                try:
                    prices = load_prices(ticker)
                except Exception:
                    prices = None
                    st.error(f"Couldn't get price data for {ticker} right now. Check the symbol, or try again "
                             "in a few minutes (the free data source sometimes limits requests).")
                if prices is not None:
                    if len(prices) < 250:
                        st.error("Not enough historical data for this ticker.")
                    else:
                        res = compute_events(prices, DIRECTION_TO_CROSS[cross_type], top_n, signal)
                        if res.empty:
                            st.warning("No crosses found.")
                        else:
                            st.session_state["result"] = {
                                "res": res, "ticker": ticker, "cross": cross_type, "signal": signal,
                                "prices": prices,
                                "through": prices.index[-1].strftime("%m/%d/%Y"),
                                "run": datetime.now(ZoneInfo("America/New_York")).strftime("%m/%d/%Y"),
                            }

    r = st.session_state.get("result")
    if r:
        sig = r["signal"]
        dir_txt = {"both": "", "above": " · Above only", "below": " · Below only"}[r["cross"]]
        title = f"{APP_NAME} · {r['ticker']}: {sig} Signals{dir_txt}"
        foot = footer_text(r["through"], r["run"])
        st.markdown(stats_html(r["res"], sig, r["ticker"], r["prices"].index[-1]), unsafe_allow_html=True)
        st.plotly_chart(build_chart(r["prices"], r["res"], sig, r["ticker"], log_scale), width="stretch",
                        config={"displaylogo": False, "displayModeBar": False, "scrollZoom": False,
                                "doubleClick": "reset"})
        header, body, summary = build_model(r["res"], trimmed)
        st.markdown(build_html(header, body, summary, title, foot), unsafe_allow_html=True)
        st.caption("Swipe the table sideways to see every horizon. – means that window hasn't finished yet.")
        fname = f"ProbEdge_{r['ticker']}_{re.sub(r'[^A-Za-z0-9]+', '_', sig).strip('_')}.png"
        st.download_button("Download table as PNG", render_png(r["res"], trimmed, title, foot),
                           fname, "image/png", on_click="ignore")
        render_ma_dca(r)


def render_ma_dca(r: dict):
    """MA Cross vs. Buy-and-Hold vs. Monthly DCA: the same comparison table and equity chart as the Crash study."""
    prices = r["prices"]
    sig = r["signal"]
    st.markdown("---")
    st.markdown(f'<b style="color:{NAVY};font-size:1.05rem">Strategy vs. buy-and-hold vs. monthly DCA</b>', unsafe_allow_html=True)
    st.markdown(
        "All three columns start with the **same dollars**. They do not add new money on each signal.\n\n"
        "**Strategy** — The full amount is invested only while the signal is bullish. "
        f"On each {SIGNALS[sig]['bull']}, that same pile of cash buys at the close. "
        f"On each {SIGNALS[sig]['bear']}, everything is sold back to cash. Cash earns nothing while it sits out. "
        "If the window opens and the signal is already bullish, it starts fully invested on day one.\n\n"
        "**Buy & hold** — The same dollars go in on the first day of the window and are never sold. The signal is ignored.\n\n"
        "**Monthly DCA** — The same dollars are split into equal monthly buys from the start of the window to the end. "
        "Buys follow the calendar, not the signal."
    )
    with st.container(key="ma_dca_controls"):
        capital = st.number_input("Starting capital ($)", min_value=100, max_value=10_000_000, value=10_000, step=500,
                                  key="ma_dca_cap")
        range_key = st.segmented_control("Date range", list(CD_RANGES), default="Max", key="ma_dca_range") or "Max"
        start = None
        if range_key == "Custom":
            start = pd.Timestamp(st.date_input("Start date", value=date(2015, 1, 1), min_value=prices.index[0].date(),
                                               max_value=date.today(), key="ma_dca_start"))
        log_dca = st.toggle("Log scale", value=True, key="ma_dca_log")
    if range_key == "Custom":
        w, wlabel = cs.window_slice(prices, start=start), f"from {start:%m/%d/%Y}"
    elif range_key == "Max":
        w, wlabel = prices, "Max"
    else:
        w, wlabel = cs.window_slice(prices, years=CD_RANGES[range_key]), range_key
    if len(w) < 30:
        st.error("Not enough price history inside that date range.")
        return
    fast, slow = signal_lines(prices, sig)
    bull, bear = cs.cross_flags(prices, fast, slow, SIGNALS[sig]["kind"])
    res = cs.ma_cross_strategy(w, bull, bear, float(capital))
    bh = cs.buy_and_hold(w, float(capital))
    dca = cs.monthly_dca(w, float(capital), w.index[0])
    start_state = "fully invested on day one, because the signal was already bullish" if res["started_invested"] else "in cash, waiting for the first bullish signal"
    st.caption(
        f"Window: {w.index[0]:%m/%d/%Y} → {w.index[-1]:%m/%d/%Y} ({wlabel}). "
        f"This run: {usd(capital)} starts {start_state}. "
        f"{res['n_trades']} round trips ({res['n_closed']} closed{', 1 still open' if res['n_open'] else ''}). "
        f"Money was in the market {res['time_in_mkt']:.0f}% of the days"
        f"{' and is invested now' if res['in_market_now'] else ' and is in cash now'}."
    )
    st.markdown(ctu.compare_html(
        res, bh, dca,
        note=("Strategy uses the same starting dollars over and over: all of it buys on a bullish signal "
              "and all of it returns to cash on a bearish signal. It is not a new deposit each time. "
              "Buy & hold invests that same amount once, on the first day, and never sells. "
              "Monthly DCA splits that same amount into equal monthly buys and ignores the signal."),
    ), unsafe_allow_html=True)
    with st.container(key="cd_charts"):
        ca, cb = st.columns(2)
        with ca:
            st.markdown(f'<b style="color:{NAVY}">{html.escape(r["ticker"])} price, MA Cross buys and sells</b>',
                        unsafe_allow_html=True)
            st.plotly_chart(ctu.price_chart(res, r["ticker"], log_dca), width="stretch", config=PLOT_CFG)
        with cb:
            st.markdown(f'<b style="color:{NAVY}">Strategy equity vs. buy-and-hold and monthly DCA</b>',
                        unsafe_allow_html=True)
            st.plotly_chart(ctu.equity_chart(res, bh, dca, log_dca), width="stretch", config=PLOT_CFG)
    st.caption("Price returns on Close, split-adjusted, no dividends, no taxes, fees or interest on cash. "
               "Moving averages use the full price history, so a range that starts in 2000 is not delayed by warm-up.")


# ================================================================ Crash Dip-Buy Study


# ================================================================ Crash Dip-Buy Study
CD_PRESETS = {"TQQQ -30% ($2k)": ("TQQQ", 30, 2000), "QQQ -20% ($2k)": ("QQQ", 20, 2000),
              "QQQ -30% ($2k)": ("QQQ", 30, 2000), "SOXL -30% ($2k)": ("SOXL", 30, 2000)}
CD_RULES = {cs.RULE_ATH: "New All-Time High (post rule)", cs.RULE_STEP: "Every -X% step from last buy"}
CD_RULES_ALL = dict(CD_RULES, **{cs.RULE_EXIT: "After exit"})
CD_RANGES = {"Max": None, "Last 10 years": 10, "Last 5 years": 5, "Last 3 years": 3, "Last 1 year": 1, "Custom": "custom"}
CD_EXITS = {"1M": 21, "3M": 63, "6M": 126, "1Y": 252, "2Y": 504, "Custom": None}
CD_WINDOWS = {"All": None, "10Y": 10, "5Y": 5, "3Y": 3, "1Y": 1}
CD_GREEN, CD_BLUE, CD_ORANGE, CD_RED = "#00c853", "#2d3740", "#F59E0B", "#DC2626"
PLOT_CFG = {"displaylogo": False, "displayModeBar": False, "scrollZoom": False, "doubleClick": "reset"}


@st.cache_data(ttl=86400, show_spinner=False)
def load_history(ticker: str) -> pd.Series:
    return cs.fetch_prices(ticker)   # raises on failure so a failed download is not cached


def usd(v, d=0) -> str:
    if v is None or pd.isna(v):
        return "–"
    if abs(v) < 1 and v != 0:
        return f"${v:,.4f}"
    return f"${v:,.{d}f}"


def px_fmt(v) -> str:
    return "–" if v is None or pd.isna(v) else (f"${v:,.2f}" if abs(v) >= 1 else f"${v:,.4f}")


def _cd_apply_preset():
    sel = st.session_state.get("cd_preset")
    if sel in CD_PRESETS:
        t, thr, amt = CD_PRESETS[sel]
        st.session_state["cd_ticker"], st.session_state["cd_thr"], st.session_state["cd_amt"] = t, thr, amt


def _cd_clear_preset():
    st.session_state["cd_preset"] = None


def cd_tile(k, v, sub="", cls=""):
    return (f'<div class="pe-tile"><div class="k">{html.escape(k)}</div><div class="v {cls}">{v}</div>'
            + (f'<div class="s">{sub}</div>' if sub else "") + "</div>")


def cd_kpi_html(r: dict, ticker: str) -> str:
    s = r["status"]
    thr = int(round(r["threshold"] * 100))
    xi = r["xirr"]
    e = html.escape
    if s["armed"]:
        nt = cd_tile("Next buy trigger", e(px_fmt(s["trigger"])),
                     '<span class="cd-flag on">ARMED</span> buys at a close ≤ this')
    elif s["trigger"] is not None:
        nt = cd_tile("Next buy trigger", e(px_fmt(s["trigger"])),
                     f'<span class="cd-flag off">STEP</span> or new high > {e(px_fmt(s["rearm_above"]))}')
    else:
        nt = cd_tile("Next buy trigger", f'New high > {e(px_fmt(s["rearm_above"]))}',
                     f'<span class="cd-flag off">WAITING</span> then −{thr}% from it (now {e(px_fmt(s["trigger_after_rearm"]))})')
    tiles = [
        cd_tile("Total invested", e(usd(r["invested"])), f'{r["n_buys"]} buys × {e(usd(r["amount"]))}'),
        cd_tile("Portfolio value", e(usd(r["value"])), f'{r["shares"]:,.2f} shares held'),
        cd_tile("Return multiple", f'{r["multiple"]:.2f}x', f'{r["total_return"]:+,.0f}% total return',
                "pos" if r["total_return"] > 0 else "neg"),
        cd_tile("XIRR (annualized)", "–" if pd.isna(xi) else f"{xi * 100:.1f}%",
                "money-weighted" if not pd.isna(xi) else "needs 1Y+ held", "" if pd.isna(xi) else ("pos" if xi > 0 else "neg")),
        cd_tile("Total buys", f'{r["n_buys"]}', f'{r["trades"]["Date"].iloc[0]:%m/%d/%Y} → {r["trades"]["Date"].iloc[-1]:%m/%d/%Y}'),
        cd_tile("Max portfolio drawdown", f'{r["max_dd"]:.1f}%', f'trough {r["max_dd_date"]:%m/%d/%Y}', "neg"),
        cd_tile("Drawdown from ATH now", f'{s["dd_now"] * 100:.1f}%',
                f'ATH {e(px_fmt(s["ath"]))} · {s["ath_date"]:%m/%d/%Y}', "neg" if s["dd_now"] < -0.0005 else ""),
        nt,
    ]
    return (f'<div class="pe-stats"><div class="hd"><b>Crash Dip-Buy · KPIs</b>'
            f'<span>{e(ticker)} · −{thr}% from ATH · {e(CD_RULES[r["rule"]].replace("X", str(thr)))}</span></div>'
            f'<div class="cd-grid">{str.join(str(), tiles)}</div></div>')


def cd_compare_html(r: dict, d: dict | None) -> str:
    if d is None:
        return ""
    def row(lab, a, b, win=None):
        ca = ' class="win"' if win == "a" else ""
        cb = ' class="win"' if win == "b" else ""
        return f"<tr><td>{lab}</td><td{ca}>{a}</td><td{cb}>{b}</td></tr>"
    def pick(x, y, higher=True):
        if pd.isna(x) or pd.isna(y) or x == y:
            return None
        return "a" if (x > y) == higher else "b"
    xa, xb = r["xirr"], d["xirr"]
    sub = lambda dt: f'<br><span style="color:{MUTED};font-size:11px">{dt:%m/%d/%Y}</span>'
    rows = [
        row("Capital invested", usd(r["invested"]), usd(d["invested"])),
        row("Ending value", usd(r["value"]), usd(d["value"]), pick(r["value"], d["value"])),
        row("Multiple", f'{r["multiple"]:.2f}x', f'{d["multiple"]:.2f}x', pick(r["multiple"], d["multiple"])),
        row("Total return", f'{r["total_return"]:+,.0f}%', f'{d["total_return"]:+,.0f}%', pick(r["total_return"], d["total_return"])),
        row("XIRR", "–" if pd.isna(xa) else f"{xa * 100:.1f}%", "–" if pd.isna(xb) else f"{xb * 100:.1f}%", pick(xa, xb)),
        row("Max drawdown (peak→trough)", f'{r["max_dd"]:.1f}%' + sub(r["max_dd_date"]),
            f'{d["max_dd"]:.1f}%' + sub(d["max_dd_date"]), pick(r["max_dd"], d["max_dd"])),
    ]
    diff = (r["value"] / d["value"] - 1) * 100
    verdict = (f'Crash-only ended <b>{abs(diff):.0f}% {"above" if diff >= 0 else "below"}</b> monthly DCA with the same '
               f'{usd(r["invested"])} (DCA = {usd(d["each"], 2)} on the first trading day of each of {d["n"]} months, '
               f'from {r["start"]:%m/%d/%Y}).')
    return (f'<div class="pe-stats"><div class="hd"><b>Crash-Only vs. Monthly DCA</b><span>same total capital</span></div>'
            f'<div class="pe-scroll"><table class="cd-cmp"><thead><tr><th></th><th>Crash-only</th><th>Monthly DCA</th></tr></thead>'
            f'<tbody>{str.join(str(), rows)}</tbody></table></div>'
            f'<div style="padding:9px 12px;font-size:12.5px;color:{INK};line-height:1.4;">{verdict}</div></div>')


def _window(obj, years):
    if years is None:
        return obj
    return obj.loc[obj.index[-1] - pd.DateOffset(years=years):]


def cd_price_chart(r: dict, ticker: str, log: bool, years) -> go.Figure:
    p = _window(r["prices"], years)
    a = r["ath"].reindex(p.index)
    thr = r["threshold"]
    tr = r["trades"]
    tr = tr[tr["Date"] >= p.index[0]]
    fig = go.Figure()
    fig.add_trace(go.Scatter(x=p.index, y=p.values, name="Price", mode="lines", line=dict(color="#334155", width=1.4),
                             hovertemplate="%{x|%m/%d/%Y}<br>$%{y:,.2f}<extra>Price</extra>"))
    fig.add_trace(go.Scatter(x=a.index, y=a.values, name="All-time high", mode="lines",
                             line=dict(color=CD_ORANGE, width=2.2), hovertemplate="$%{y:,.2f}<extra>ATH</extra>"))
    fig.add_trace(go.Scatter(x=a.index, y=(a * (1 - thr)).values, name=f"−{int(round(thr * 100))}% trigger line",
                             mode="lines", line=dict(color=CD_RED, width=1, dash="dot"),
                             hovertemplate="$%{y:,.2f}<extra>trigger</extra>"))
    for typ, sym, nm in (("Crash", "circle", "Crash buy"), ("Step", "diamond", "Step buy")):
        t = tr[tr["Type"] == typ]
        if t.empty:
            continue
        fig.add_trace(go.Scatter(
            x=t["Date"], y=t["Price"], mode="markers", name=f"{nm} ({len(t)})",
            marker=dict(symbol=sym, size=15, color=CD_GREEN, line=dict(color="white", width=2)),
            customdata=np.stack([t["Drawdown"].values, t["Gain"].values], axis=-1),
            hovertemplate=f"<b>{nm}</b> %{{x|%m/%d/%Y}}<br>Close $%{{y:,.2f}}<br>Drawdown %{{customdata[0]:.1f}}%"
                          "<br>Gain since %{customdata[1]:+,.0f}%<extra></extra>"))
    fig.update_layout(
        template="plotly_white", height=400, margin=dict(l=4, r=4, t=48, b=8), dragmode=False,
        font=dict(family='-apple-system,BlinkMacSystemFont,"Segoe UI",Roboto,Helvetica,Arial,sans-serif', size=12, color=INK),
        legend=dict(orientation="h", yanchor="bottom", y=1.0, x=0, xanchor="left", font=dict(size=10.5),
                    bgcolor="rgba(0,0,0,0)", itemsizing="constant"),
        hovermode="closest", paper_bgcolor="white", plot_bgcolor="white",
        xaxis=dict(showgrid=False, type="date", tickfont=dict(size=11, color=MUTED), fixedrange=True),
        yaxis=dict(type="log" if log else "linear", gridcolor="#e6ebf1", tickprefix="$", fixedrange=True,
                   tickformat=",.2~f", tickfont=dict(size=11, color=MUTED)))
    return fig


def cd_portfolio_chart(r: dict, d: dict | None, log: bool, years) -> go.Figure:
    pf = _window(r["portfolio"], years)
    fig = make_subplots(rows=2, cols=1, shared_xaxes=True, row_heights=[0.68, 0.32], vertical_spacing=0.05)
    fig.add_trace(go.Scatter(x=pf.index, y=pf["Value"], name="Portfolio value", mode="lines",
                             line=dict(color=CD_BLUE, width=2.4), hovertemplate="$%{y:,.0f}<extra>Value</extra>"), 1, 1)
    fig.add_trace(go.Scatter(x=pf.index, y=pf["Invested"], name="Cash invested", mode="lines",
                             line=dict(color=CD_ORANGE, width=2.2, shape="hv"), hovertemplate="$%{y:,.0f}<extra>Invested</extra>"), 1, 1)
    if d is not None:
        dv = _window(d["portfolio"]["Value"], years)
        dv = dv[dv.index >= pf.index[0]] if len(pf) else dv
        fig.add_trace(go.Scatter(x=dv.index, y=dv.values, name="Monthly DCA value", mode="lines",
                                 line=dict(color="#94A3B8", width=1.6, dash="dash"),
                                 hovertemplate="$%{y:,.0f}<extra>Monthly DCA</extra>"), 1, 1)
    fig.add_trace(go.Scatter(x=pf.index, y=pf["Drawdown"], name="Portfolio drawdown", mode="lines", fill="tozeroy",
                             line=dict(color=CD_RED, width=1.2), fillcolor="rgba(220,38,38,0.18)",
                             hovertemplate="%{y:.1f}%<extra>Drawdown</extra>"), 2, 1)
    fig.update_layout(
        template="plotly_white", height=470, margin=dict(l=4, r=4, t=48, b=8), dragmode=False,
        font=dict(family='-apple-system,BlinkMacSystemFont,"Segoe UI",Roboto,Helvetica,Arial,sans-serif', size=12, color=INK),
        legend=dict(orientation="h", yanchor="bottom", y=1.0, x=0, xanchor="left", font=dict(size=10.5),
                    bgcolor="rgba(0,0,0,0)", itemsizing="constant"),
        hovermode="x unified", paper_bgcolor="white", plot_bgcolor="white")
    fig.update_xaxes(showgrid=False, tickfont=dict(size=11, color=MUTED), fixedrange=True)
    fig.update_yaxes(gridcolor="#e6ebf1", tickfont=dict(size=11, color=MUTED), fixedrange=True)
    fig.update_yaxes(type="log" if log else "linear", tickprefix="$", tickformat="~s", row=1, col=1)
    fig.update_yaxes(ticksuffix="%", tickformat=".0f", row=2, col=1)
    return fig


def cd_trade_model(r: dict):
    tr = r["trades"].sort_values("Date", ascending=False)
    header = ["Date", "Type", "Prior ATH", "Trigger", "Buy price", "Drawdown", "Invested", "Shares", "Value today", "Gain"]
    body = []
    for _, t in tr.iterrows():
        gf, gg = cell_style("Gain", t["Gain"])
        df_, dg = cell_style(DD_LABEL, t["Drawdown"])
        body.append([
            {"t": t["Date"].strftime("%m/%d/%Y"), "fill": None, "fg": INK}, {"t": t["Type"], "fill": None, "fg": INK},
            {"t": px_fmt(t["PriorATH"]), "fill": None, "fg": INK}, {"t": px_fmt(t["Trigger"]), "fill": None, "fg": INK},
            {"t": px_fmt(t["Price"]), "fill": None, "fg": INK},
            {"t": pct(t["Drawdown"]), "fill": df_, "fg": dg},
            {"t": usd(t["Cash"]), "fill": None, "fg": INK}, {"t": f'{t["Shares"]:,.3f}', "fill": None, "fg": INK},
            {"t": usd(t["ValueToday"]), "fill": None, "fg": INK},
            {"t": pct(t["Gain"], True), "fill": gf, "fg": gg}])
    gf, gg = cell_style("Gain", r["total_return"])
    tot = [{"t": "Total", "fill": AVG_BG, "fg": NAVY}, {"t": f'{r["n_buys"]} buys', "fill": AVG_BG, "fg": NAVY}] + \
          [{"t": "", "fill": AVG_BG, "fg": NAVY}] * 4 + \
          [{"t": usd(r["invested"]), "fill": AVG_BG, "fg": NAVY}, {"t": f'{r["shares"]:,.3f}', "fill": AVG_BG, "fg": NAVY},
           {"t": usd(r["value"]), "fill": AVG_BG, "fg": NAVY}, {"t": pct(r["total_return"], True), "fill": gf or AVG_BG, "fg": gg}]
    return header, body, [tot]


def cd_forward_model(fw: pd.DataFrame):
    labs = [h[0] for h in cs.FWD_HORIZONS]
    header = ["Date", "Buy price"] + labs
    body = []
    for _, t in fw.sort_values("Date", ascending=False).iterrows():
        cells = [{"t": t["Date"].strftime("%m/%d/%Y"), "fill": None, "fg": INK}, {"t": px_fmt(t["Price"]), "fill": None, "fg": INK}]
        for c in labs:
            f, g = cell_style(c, t[c])
            cells.append({"t": pct(t[c], True), "fill": f, "fg": g})
        body.append(cells)
    def trim(s):
        s = s.dropna().sort_values()
        return s.iloc[1:-1].mean() if len(s) >= 3 else np.nan
    summ = []
    for name, fn in (("Average", lambda s: s.dropna().mean() if s.notna().any() else np.nan),
                     ("Trimmed Mean", trim),
                     ("% Positive", lambda s: (s.dropna() > 0).mean() * 100 if s.notna().any() else np.nan)):
        cells = [{"t": name, "fill": AVG_BG, "fg": NAVY}, {"t": "", "fill": AVG_BG, "fg": NAVY}]
        for c in labs:
            v = fn(fw[c])
            if name == "% Positive":
                cells.append({"t": "–" if pd.isna(v) else f"{v:.0f}%", "fill": AVG_BG, "fg": NAVY})
            else:
                f, g = cell_style(c, v)
                cells.append({"t": pct(v, True), "fill": f or AVG_BG, "fg": g})
        summ.append(cells)
    return header, body, summ


def render_crash_study():
    st.session_state.setdefault("cd_preset", "TQQQ -30% ($2k)")
    st.session_state.setdefault("cd_ticker", "TQQQ")
    st.session_state.setdefault("cd_thr", 30)
    st.session_state.setdefault("cd_amt", 2000)
    st.markdown('<div class="pe-mode-note">Buy a fixed amount only on the first day a stock or ETF closes X% below its '
                'running all-time-high close, then wait for a new all-time high before buying again. Never sell.</div>',
                unsafe_allow_html=True)
    with st.expander("⚙️ Study controls", expanded=True):
        with st.container(key="cd_controls"):
            st.pills("Quick presets", list(CD_PRESETS), selection_mode="single", key="cd_preset",
                     on_change=_cd_apply_preset)
            c1, c2 = st.columns([1, 1])
            ticker = c1.text_input("Ticker", key="cd_ticker", on_change=_cd_clear_preset).upper().strip()
            amount = c2.number_input("Buy amount per crash ($)", min_value=100, max_value=10_000_000, step=100,
                                     key="cd_amt", on_change=_cd_clear_preset)
            thr = st.slider("Drawdown threshold from all-time high (%)", 5, 80, key="cd_thr", on_change=_cd_clear_preset)
            range_key = st.segmented_control("Date range", list(CD_RANGES), default="Max", key="cd_range") or "Max"
            start = None
            if range_key == "Custom":
                start = pd.Timestamp(st.date_input("Start date", value=date(2010, 1, 1), min_value=date(1970, 1, 1),
                                                   max_value=date.today(), key="cd_start_date"))
            exit_mode = st.radio("Exit rule", ["Hold forever", "Timed exit"], horizontal=True, key="cd_exit_mode")
            timed = exit_mode == "Timed exit"
            hold_days = None
            if timed:
                hp = st.segmented_control("Holding period (sell at that day's close)", list(CD_EXITS), default="6M",
                                          key="cd_hold") or "6M"
                hold_days = CD_EXITS[hp]
                if hp == "Custom":
                    hold_days = int(st.number_input("Custom holding period (trading days)", min_value=1, max_value=2520,
                                                    value=126, step=1, key="cd_hold_custom"))
            rule_opts = list(CD_RULES) + ([cs.RULE_EXIT] if timed else [])
            if st.session_state.get("cd_rule") not in rule_opts:
                st.session_state["cd_rule"] = cs.RULE_EXIT if timed else cs.RULE_ATH
            if timed and "cd_rule_timed_seen" not in st.session_state:
                st.session_state["cd_rule_timed_seen"] = True
                st.session_state["cd_rule"] = cs.RULE_EXIT
            rule_key = st.selectbox("Re-arm rule", rule_opts,
                                    format_func=lambda k: CD_RULES_ALL[k].replace("X", str(thr)), key="cd_rule")
            if timed and rule_key == cs.RULE_EXIT:
                st.caption("After exit: one open position at a time. After a sale, the peak resets and becomes the highest "
                           "close since the exit date; the next buy is the first close X% below that peak.")
            elif timed and rule_key == cs.RULE_ATH:
                st.caption("New high: a buy happens on the first X% drop from the running peak, and the next buy waits for a "
                           "new peak high. Each buy is sold after its own holding period, so positions can overlap.")
            elif timed:
                st.caption("Step: like New high, plus extra buys every further X% drop from the last buy. Each buy is sold "
                           "after its own holding period, so positions can overlap.")
            elif range_key != "Max":
                st.caption("Hold forever: buys are kept, never sold. The peak is the highest close since the window start.")
    windowed = range_key != "Max"
    if timed or windowed:
        log_scale = st.toggle("Log scale", value=True, key="cd_log")
        win_label = "All"
    else:
        t1, t2 = st.columns([1, 2])
        log_scale = t1.toggle("Log scale", value=True, key="cd_log")
        win_label = t2.segmented_control("Chart window", list(CD_WINDOWS), default="All", key="cd_win",
                                         label_visibility="collapsed") or "All"
    if not re.fullmatch(r"[A-Z0-9.\-^=]{1,15}", ticker or ""):
        st.error("That doesn't look like a ticker. Try something like TQQQ.")
        return
    try:
        with st.spinner(f"Loading {ticker}…"):
            prices = load_history(ticker)
    except Exception:
        st.error(f"Couldn't get price data for {ticker} right now. Check the symbol, or try again in a few minutes.")
        return
    if len(prices) < 60:
        st.error("Not enough price history for this ticker.")
        return
    if timed or windowed:
        if range_key == "Custom":
            w = cs.window_slice(prices, start=start)
            wlabel = f"from {start:%m/%d/%Y}"
        elif range_key == "Max":
            w, wlabel = prices, "Max"
        else:
            w = cs.window_slice(prices, years=CD_RANGES[range_key])
            wlabel = range_key
        if len(w) < 30:
            st.error("Not enough price history inside that date range.")
            return
        st.caption(f"Window: {w.index[0]:%m/%d/%Y} → {w.index[-1]:%m/%d/%Y}. The running peak is computed only from closes "
                   "inside this window (it starts at the window's first close), so earlier highs are ignored.")
        render_timed_results(ticker, w, thr, amount, rule_key, hold_days if timed else None, wlabel, log_scale)
        return
    try:
        r = cs.run_study(prices, thr, amount, start=start, rule=rule_key)
    except ValueError:
        st.error("The start date is after the last available price.")
        return
    through = prices.index[-1].strftime("%m/%d/%Y")
    run_date = datetime.now(ZoneInfo("America/New_York")).strftime("%m/%d/%Y")
    s = r["status"]
    if r["trades"].empty:
        trig = px_fmt(s["trigger"]) if s["trigger"] else f"after a new high above {px_fmt(s['rearm_above'])}"
        st.info(f"{ticker} never closed {thr}% below its all-time high after {r['start']:%m/%d/%Y}, so there were no buys. "
                f"Now {s['dd_now'] * 100:.1f}% from its high of {px_fmt(s['ath'])}; next trigger {trig}.")
        return
    d = cs.monthly_dca(prices, r["invested"], r["start"])
    st.markdown(cd_kpi_html(r, ticker), unsafe_allow_html=True)
    st.markdown(cd_compare_html(r, d), unsafe_allow_html=True)
    yrs = CD_WINDOWS[win_label]
    with st.container(key="cd_charts"):
        ca, cb = st.columns(2)
        with ca:
            st.markdown(f'<b style="color:{NAVY}">{html.escape(ticker)} price, all-time high & crash buys</b>', unsafe_allow_html=True)
            st.plotly_chart(cd_price_chart(r, ticker, log_scale, yrs), width="stretch", config=PLOT_CFG)
        with cb:
            st.markdown(f'<b style="color:{NAVY}">Portfolio value vs. cash invested</b>', unsafe_allow_html=True)
            st.plotly_chart(cd_portfolio_chart(r, d, log_scale, yrs), width="stretch", config=PLOT_CFG)
    foot = (f"{APP_NAME}  |  {SOURCE}  |  Price returns on Close, split-adjusted, no dividends, no taxes or fees  |  "
            f"Data through {through}, run {run_date}  |  {DISCLAIMER}")
    ttl = f"{ticker} crash buys: −{thr}% from ATH, {usd(amount)} each"
    h, b, sm = cd_trade_model(r)
    st.markdown(build_html(h, b, sm, "Trade log (newest first)", foot), unsafe_allow_html=True)
    log_df = r["trades"].rename(columns={"PriorATH": "Prior ATH", "Trigger": "Trigger Price", "Price": "Buy Price",
                                         "Drawdown": "Drawdown %", "Cash": "Cash Invested", "Shares": "Shares Bought",
                                         "ValueToday": "Value Today", "Gain": "Gain %"})
    log_df["Date"] = log_df["Date"].dt.strftime("%Y-%m-%d")
    st.download_button("Download trade log (CSV)", log_df.round(4).to_csv(index=False).encode(),
                       f"ProbEdge_{ticker}_crash_buys_{thr}pct.csv", "text/csv", on_click="ignore")
    fw = cs.forward_returns(prices, r["trades"])
    fh, fb, fs = cd_forward_model(fw)
    st.markdown(build_html(fh, fb, fs, f"Forward returns after each crash buy · {ttl}", foot), unsafe_allow_html=True)
    st.caption("Swipe the tables sideways to see every column. – means that window hasn't finished yet. "
               "Horizons: 1M=21, 3M=63, 6M=126, 1Y=252, 3Y=756, 5Y=1260 trading days. "
               "The all-time high uses the full price history; with a custom start, a study that begins inside a crash "
               "waits for a new high. Monthly DCA starts on the study's first trading day.")


def render_timed_results(ticker, prices_all, thr, amount, rule, hold_days, window_label, log_scale):
    """Results for timed exit (any re-arm) or hold-forever on a window whose peak starts inside the window."""
    w = prices_all
    r = cs.simulate(w, thr, amount, rule, hold_days)
    thr_i = int(thr)
    exit_txt = "hold forever" if hold_days is None else f"exit after {hold_days} trading days"
    label = f"−{thr_i}% · {exit_txt} · {CD_RULES_ALL[r['rule']]} · {window_label}"
    through = prices_all.index[-1].strftime("%m/%d/%Y")
    run_date = datetime.now(ZoneInfo("America/New_York")).strftime("%m/%d/%Y")
    if r["n_trades"] == 0:
        head, det = ctu.live_status_text(r, thr_i)
        st.info(f"{ticker} never triggered a −{thr_i}% buy in this window ({r['start']:%m/%d/%Y} → {r['end']:%m/%d/%Y}). "
                f"Live status: {head}.")
        return
    bh = cs.buy_and_hold(w, r["invested"])
    dca = cs.monthly_dca(w, r["invested"], w.index[0])
    st.markdown(ctu.kpi_html(r, ticker, label), unsafe_allow_html=True)
    st.markdown(ctu.compare_html(r, bh, dca), unsafe_allow_html=True)
    with st.container(key="cd_charts"):
        ca, cb = st.columns(2)
        with ca:
            st.markdown(f'<b style="color:{NAVY}">{html.escape(ticker)} price, buys and sells</b>', unsafe_allow_html=True)
            st.plotly_chart(ctu.price_chart(r, ticker, log_scale), width="stretch", config=PLOT_CFG)
        with cb:
            st.markdown(f'<b style="color:{NAVY}">Strategy equity vs. buy-and-hold and monthly DCA</b>', unsafe_allow_html=True)
            st.plotly_chart(ctu.equity_chart(r, bh, dca, log_scale), width="stretch", config=PLOT_CFG)
    foot = (f"{APP_NAME}  |  {SOURCE}  |  Price returns on Close, split-adjusted, no dividends, no taxes or fees  |  "
            f"Window {r['start']:%m/%d/%Y} → {r['end']:%m/%d/%Y}  |  Data through {through}, run {run_date}  |  {DISCLAIMER}")
    h, b, sm = ctu.trade_model(r)
    st.markdown(build_html(h, b, sm, "Trade log (newest first) · open trades are marked to market at the last close", foot),
                unsafe_allow_html=True)
    log_df = r["trades"].copy()
    log_df["BuyDate"] = log_df["BuyDate"].dt.strftime("%Y-%m-%d")
    log_df["SellDate"] = log_df["SellDate"].dt.strftime("%Y-%m-%d").fillna("")
    log_df = log_df.rename(columns={"BuyDate": "Buy Date", "BuyPrice": "Buy Price", "SellDate": "Sell Date",
                                   "SellPrice": "Sell Price", "DaysHeld": "Trading Days Held", "Return": "Return %",
                                   "PnL": "P&L $", "Peak": "Peak Before Buy", "Trigger": "Trigger Price"})
    st.download_button("Download trade log (CSV)", log_df.round(4).to_csv(index=False).encode(),
                       f"ProbEdge_{ticker}_timed_{thr_i}pct.csv", "text/csv", on_click="ignore")
    st.caption("Swipe the tables sideways to see every column. Open = the exit date falls after the last close, so the trade "
               "is marked to market and counted in win rate and averages. Days held are trading days. "
               "The running peak uses only closes inside the selected window.")


# ---------------------------------------------------------------- dispatch
if mode == MODES[1]:
    render_crash_study()
else:
    render_ma_study()

st.markdown(f'<div style="text-align:center;color:{MUTED};font-size:12px;margin-top:1.5rem;">'
            f"{APP_NAME} · {DISCLAIMER}</div>", unsafe_allow_html=True)
