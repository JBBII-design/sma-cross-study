"""SMA Cross Study - 50/200 SMA golden/death crosses with forward price returns.

Research only. No trading. Data: Yahoo Finance via yfinance.
"""
import html
import io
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
DISCLAIMER = "Research only, not investment advice."

st.set_page_config(page_title="SMA Cross Study", page_icon="📈", layout="centered",
                   initial_sidebar_state="collapsed")

st.markdown(f"""
<style>
#MainMenu, footer, [data-testid="stToolbar"], [data-testid="stDecoration"],
[data-testid="stStatusWidget"], [data-testid="stHeader"] {{visibility:hidden;height:0;}}
.block-container {{max-width:880px;padding-top:1.2rem;padding-bottom:2rem;}}
html, body, [class*="css"] {{font-family:-apple-system,BlinkMacSystemFont,"Segoe UI",Roboto,Helvetica,Arial,sans-serif;}}
.sma-hero {{background:linear-gradient(135deg,{NAVY},{BLUE});color:#fff;border-radius:10px;
  padding:16px 20px;margin-bottom:14px;}}
.sma-hero h1 {{color:#fff;font-size:1.65rem;margin:0;padding:0;font-weight:800;letter-spacing:-0.3px;}}
.sma-hero p {{color:#d6e4f5;margin:4px 0 0 0;font-size:0.9rem;}}
div[data-testid="stForm"] {{border:1px solid {GRID};border-radius:10px;padding:12px 14px;background:{ALT_BG};}}
.stButton button, .stDownloadButton button, div[data-testid="stFormSubmitButton"] button {{
  background:{BLUE};color:#fff;border:0;border-radius:8px;font-weight:700;width:100%;}}
.stButton button:hover, .stDownloadButton button:hover, div[data-testid="stFormSubmitButton"] button:hover
  {{background:{NAVY};color:#fff;}}
</style>
<div class="sma-hero"><h1>SMA Cross Study</h1>
<p>50/200-day moving-average golden &amp; death crosses: what happened next.</p></div>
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


def compute_events(prices: pd.Series, cross_type: str, top_n) -> pd.DataFrame:
    """Most recent golden/death crosses of the 50/200 SMA with forward returns and max drawdown.
    top_n=None shows every cross found."""
    sma50, sma200 = prices.rolling(50).mean(), prices.rolling(200).mean()
    golden = (sma50 > sma200) & (sma50.shift(1) <= sma200.shift(1))
    death = (sma50 < sma200) & (sma50.shift(1) >= sma200.shift(1))
    dates, types = [], []
    if cross_type in ("golden", "both"):
        dates += list(golden.index[golden]); types += ["Golden"] * int(golden.sum())
    if cross_type in ("death", "both"):
        dates += list(death.index[death]); types += ["Death"] * int(death.sum())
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
    return (f"{SOURCE}  |  Price returns, trading-day horizons (21/63/126/252/756/1260/2520), no dividends  |  "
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
    ax.text(0.2, 0.64, "Forward price returns after each cross  |  green = gain, red = loss",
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
    ax.text(0.2, y + 0.2, "  |  ".join(parts[:2]), fontsize=7.2, color=MUTED, va="center")
    ax.text(0.2, y + 0.42, "  |  ".join(parts[2:]), fontsize=7.2, color=MUTED, va="center")
    buf = io.BytesIO()
    fig.savefig(buf, format="png", dpi=260, facecolor="white")
    plt.close(fig)
    return buf.getvalue()


# ---------------------------------------------------------------- controls
with st.form("controls", border=True):
    c1, c2, c3 = st.columns([1, 1, 1.3])
    ticker = c1.text_input("Ticker", value="TSLA").upper().strip()
    cross_type = c2.selectbox("Cross type", ["both", "golden", "death"])
    events_choice = c3.selectbox("Events (most recent)", EVENT_OPTIONS, index=0)
    go = st.form_submit_button("Generate table")
trimmed = st.toggle("Show Trimmed Average (drops highest & lowest per horizon)", value=True)

if go:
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
                    res = compute_events(prices, cross_type, top_n)
                    if res.empty:
                        st.warning("No crosses found.")
                    else:
                        st.session_state["result"] = {
                            "res": res, "ticker": ticker, "cross": cross_type,
                            "through": prices.index[-1].strftime("%m/%d/%Y"),
                            "run": datetime.now(ZoneInfo("America/New_York")).strftime("%m/%d/%Y"),
                        }

r = st.session_state.get("result")
if r:
    title = f"{r['ticker']}: 50/200 SMA {r['cross'].title()} Crosses"
    foot = footer_text(r["through"], r["run"])
    header, body, summary = build_model(r["res"], trimmed)
    st.markdown(build_html(header, body, summary, title, foot), unsafe_allow_html=True)
    st.caption("Swipe the table sideways to see every horizon. – means that window hasn't finished yet.")
    st.download_button("Download table as PNG", render_png(r["res"], trimmed, title, foot),
                       f"{r['ticker']}_50_200_sma_crosses.png", "image/png", on_click="ignore")

st.markdown(f'<div style="text-align:center;color:{MUTED};font-size:12px;margin-top:1.5rem;">'
            f"SMA Cross Study · {DISCLAIMER}</div>", unsafe_allow_html=True)
