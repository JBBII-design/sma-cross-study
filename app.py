"""Prob Edge - moving-average signal study with forward price returns (formerly SMA Cross Study).

Research only. No trading. Data: Yahoo Finance via yfinance.
"""
import base64
import html
import io
import os
import re
from datetime import datetime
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

# ---------------------------------------------------------------- constants
HORIZONS = [("30d", 21), ("90d", 63), ("180d", 126), ("1Y", 252),
            ("3Y", 756), ("5Y", 1260), ("10Y", 2520)]   # trading-day approximations
DD_WINDOW = 1260                                         # max drawdown window: 5Y after the cross
DD_LABEL = "Max DD (5Y)"
H_LABELS = [h[0] for h in HORIZONS]
VALUE_COLS = H_LABELS + [DD_LABEL]

NAVY, BLUE = "#12365a", "#1f5fa8"
GREEN_BG, GREEN_TX = "#cdeedb", "#14663a"
RED_BG, RED_TX = "#f8d3d3", "#a02323"
ALT_BG, WHITE, GRID, INK, MUTED = "#f3f6fa", "#ffffff", "#d5dde6", "#1b2733", "#6b7a8a"
AVG_BG = "#e4ecf5"
SOURCE = "Source: Yahoo Finance via yfinance"
EVENT_OPTIONS = ["All", "5", "10", "15", "20", "25", "30", "40", "50"]
APP_NAME = "Prob Edge"
APP_DIR = os.path.dirname(os.path.abspath(__file__))
LOGO_PATH = os.path.join(APP_DIR, "assets", "logo.png")   # drop Joseph's logo here later

# Signals: kind "cross" = fast MA crosses slow MA; "price" = price crosses the slow MA.
SIGNALS = {
    "50/200 SMA": {"kind": "cross", "fast": ("sma", 50), "slow": ("sma", 200),
                   "fast_name": "50-day SMA", "slow_name": "200-day SMA", "bull": "Golden", "bear": "Death"},
    "20/50 SMA": {"kind": "cross", "fast": ("sma", 20), "slow": ("sma", 50),
                  "fast_name": "20-day SMA", "slow_name": "50-day SMA", "bull": "Golden", "bear": "Death"},
    "50/150-day SMA (≈10/30-week)": {"kind": "cross", "fast": ("sma", 50), "slow": ("sma", 150),
                  "fast_name": "50-day SMA (≈10-week)", "slow_name": "150-day SMA (≈30-week)",
                  "bull": "Golden", "bear": "Death"},
    "Price crossing 200-day SMA": {"kind": "price", "fast": None, "slow": ("sma", 200),
                  "fast_name": None, "slow_name": "200-day SMA", "bull": "Cross Up", "bear": "Cross Down"},
    "12/26 EMA": {"kind": "cross", "fast": ("ema", 12), "slow": ("ema", 26),
                  "fast_name": "12-day EMA", "slow_name": "26-day EMA", "bull": "Bull cross", "bear": "Bear cross"},
}
SIGNAL_OPTIONS = list(SIGNALS)
LEGEND_NAMES = {"50-day SMA (≈10-week)": "50-day SMA", "150-day SMA (≈30-week)": "150-day SMA"}
DISCLAIMER = "Research only, not investment advice."

HAS_LOGO = os.path.isfile(LOGO_PATH)
st.set_page_config(page_title=APP_NAME, page_icon=LOGO_PATH if HAS_LOGO else "📈", layout="centered",
                   initial_sidebar_state="collapsed")

_logo = ""
if HAS_LOGO:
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
<div class="sma-hero">{_logo}<div><h1>Prob Edge</h1>
<p>Moving-average signal study: what happened next</p></div></div>
""", unsafe_allow_html=True)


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
    """Most recent bullish/bearish signals (golden/death style) with forward returns and max drawdown.
    top_n=None shows every signal found. Signal logic: the fast line (or price) crosses the slow line."""
    cfg = SIGNALS[signal]
    fast, slow = signal_lines(prices, signal)
    upper = prices if cfg["kind"] == "price" else fast
    valid = upper.notna() & slow.notna() & upper.shift(1).notna() & slow.shift(1).notna()
    bull = valid & (upper > slow) & (upper.shift(1) <= slow.shift(1))
    bear = valid & (upper < slow) & (upper.shift(1) >= slow.shift(1))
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
        f"<thead>{head}</thead><tbody>{''.join(rows)}</tbody></table></div>"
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
            f'<div class="pe-grid">{"".join(tiles)}</div></div>')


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
                                 line=dict(color="#2563EB", width=2.2),
                                 hovertemplate="$%{y:,.2f}<extra>" + fast_name + "</extra>"))
    fig.add_trace(go.Scatter(x=prices.index, y=prices.values, name="Price", mode="lines", opacity=0.8, legendrank=100,
                             line=dict(color="#334155", width=1.2),
                             hovertemplate="%{x|%m/%d/%Y}<br>$%{y:,.2f}<extra>Price</extra>"))
    for label, sym, color in ((cfg["bull"], "triangle-up", "#16A34A"),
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
with st.form("controls", border=True):
    c1, c2 = st.columns([1, 2])
    ticker = c1.text_input("Ticker", value="TSLA").upper().strip()
    signal = c2.selectbox("Signal", SIGNAL_OPTIONS, index=0)
    c3, c4 = st.columns([1, 1])
    cross_type = c3.selectbox("Direction", ["both", "bullish", "bearish"],
                              format_func=lambda v: {"both": "Both", "bullish": "Bullish (golden / cross up)",
                                                     "bearish": "Bearish (death / cross down)"}[v])
    events_choice = c4.selectbox("Signals shown (most recent)", EVENT_OPTIONS, index=0)
    submitted = st.form_submit_button("Generate study")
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
                    direction = {"both": "both", "bullish": "golden", "bearish": "death"}[cross_type]
                    res = compute_events(prices, direction, top_n, signal)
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
    dir_txt = {"both": "", "bullish": " · Bullish only", "bearish": " · Bearish only"}[r["cross"]]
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

st.markdown(f'<div style="text-align:center;color:{MUTED};font-size:12px;margin-top:1.5rem;">'
            f"{APP_NAME} · {DISCLAIMER}</div>", unsafe_allow_html=True)
