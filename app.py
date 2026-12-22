import base64
from pathlib import Path

import streamlit as st
import yfinance as yf
import pandas as pd
import plotly.graph_objects as go
import requests
from datetime import date, timedelta

st.set_page_config(page_title="ProbEdge", layout="centered")


def _yf_series(df, field):
    """Return a 1-D numeric Series from a yfinance download, including MultiIndex columns."""
    if df is None or getattr(df, "empty", True):
        return pd.Series(dtype="float64")
    cols = df.columns
    block = None
    if isinstance(cols, pd.MultiIndex):
        level0 = cols.get_level_values(0)
        level1 = cols.get_level_values(1) if cols.nlevels > 1 else []
        if field in level0:
            block = df[field]
        elif field in level1:
            block = df.xs(field, axis=1, level=1)
    elif field in cols:
        block = df[field]
    if block is None:
        return pd.Series(dtype="float64")
    if isinstance(block, pd.DataFrame):
        block = block.iloc[:, 0]
    series = pd.to_numeric(block, errors="coerce")
    if isinstance(series, pd.DataFrame):
        series = series.iloc[:, 0]
    return series.dropna()


def _nearest_friday(d):
    """Friday closest to date d. Ties cannot occur on a 7-day week."""
    days_until = (4 - d.weekday()) % 7
    days_since = (d.weekday() - 4) % 7
    if days_until == 0:
        return d
    if days_since < days_until:
        return d - timedelta(days=days_since)
    return d + timedelta(days=days_until)


def _easter_sunday(year):
    """Anonymous Gregorian algorithm for Western Easter."""
    a = year % 19
    b = year // 100
    c = year % 100
    d = b // 4
    e = b % 4
    f = (b + 8) // 25
    g = (b - f + 1) // 3
    h = (19 * a + b - d - g + 15) % 30
    i = c // 4
    k = c % 4
    l = (32 + 2 * e + 2 * i - h - k) % 7
    m = (a + 11 * h + 22 * l) // 451
    month = (h + l - 7 * m + 114) // 31
    day = ((h + l - 7 * m + 114) % 31) + 1
    return date(year, month, day)


def _is_friday_market_holiday(d):
    """True when a Friday is a full NYSE holiday, including Saturday observances."""
    if d.weekday() != 4:
        return False
    if d == _easter_sunday(d.year) - timedelta(days=2):
        return True
    fixed = {(1, 1), (6, 19), (7, 4), (12, 25)}
    if (d.month, d.day) in fixed:
        return True
    nxt = d + timedelta(days=1)
    return nxt.weekday() == 5 and (nxt.month, nxt.day) in fixed


def _weekly_expiration(friday):
    """Standard Friday weekly expiration, shifted to Thursday when Friday is a market holiday."""
    if _is_friday_market_holiday(friday):
        return friday - timedelta(days=1)
    return friday


def _next_friday_on_or_after(d):
    return d + timedelta(days=(4 - d.weekday()) % 7)


def _ladder_weekly_expiration(today):
    """Weekly expiration closest to 28 DTE, rolled forward if it would be under 25 DTE."""
    friday = _nearest_friday(today + timedelta(days=28))
    expiration = _weekly_expiration(friday)
    if (expiration - today).days < 25:
        expiration = _weekly_expiration(friday + timedelta(days=7))
    return expiration


def _weekly_expirations_in_dte_window(today, dte_min=28, dte_max=45):
    """Weekly option expirations whose DTE falls inside the inclusive window."""
    start = today + timedelta(days=dte_min)
    end = today + timedelta(days=dte_max)
    friday = _next_friday_on_or_after(start - timedelta(days=1))
    found = []
    while friday <= end + timedelta(days=1):
        expiration = _weekly_expiration(friday)
        dte = (expiration - today).days
        if dte_min <= dte <= dte_max:
            found.append((expiration, dte))
        friday += timedelta(days=7)
    return found


def _upcoming_weekly_expirations(today, count=12, max_dte=84):
    """Next weekly expirations from the upcoming Friday through about 84 DTE."""
    friday = _next_friday_on_or_after(today)
    found = []
    while len(found) < count:
        expiration = _weekly_expiration(friday)
        dte = (expiration - today).days
        if dte > max_dte:
            break
        if dte > 0:
            found.append((expiration, dte))
        friday += timedelta(days=7)
    return found


def _expiration_choice_label(expiration, dte):
    weeks = dte / 7.0
    return f"{expiration.strftime('%a, %b %-d')} ({weeks:.1f}w · {dte}d)"


def _header_drawing(filename, alt):
    path = Path(__file__).resolve().parent / "static" / filename
    b64 = base64.b64encode(path.read_bytes()).decode("ascii")
    return (
        f'<img src="data:image/png;base64,{b64}" alt="{alt}" width="68" height="68" '
        'style="width:68px;height:68px;display:block;" />'
    )


st.markdown(f"""
<div style="font-family:Georgia,'Times New Roman',serif;text-align:center;padding:8px 0 4px;border-bottom:3px double #1a1f24;margin-bottom:6px;">
  <div style="display:flex;align-items:center;justify-content:center;gap:12px;">
    {_header_drawing("header-bull-left-bear-right.png", "Bull on the left, bear on the right")}
    <div style="font-size:42px;font-weight:700;letter-spacing:1px;color:#1a1f24;line-height:1;">ProbEdge</div>
    {_header_drawing("header-bear-left-bull-right.png", "Bear on the left, bull on the right")}
  </div>
</div>
""", unsafe_allow_html=True)

today = date.today()
st.markdown(f"""
<div style="font-family:Georgia,serif;text-align:center;font-size:14px;color:#1a1f24;padding:6px 0 10px;border-bottom:1px solid #1a1f24;margin-bottom:14px;">
  {today.strftime('%A, %B %-d, %Y')}
</div>
""", unsafe_allow_html=True)

try:
    # Unadjusted daily closes match ThinkorSwim RSP_SPY_Breadth (ratio and 20/50/200 SMAs).
    rsp = yf.download("RSP", period="2y", progress=False, auto_adjust=False)
    spy_breadth = yf.download("SPY", period="2y", progress=False, auto_adjust=False)
    rsp_c = _yf_series(rsp, "Close")
    spy_c = _yf_series(spy_breadth, "Close")
    common = rsp_c.index.intersection(spy_c.index)
    ratio = (rsp_c.loc[common] / spy_c.loc[common]).dropna()
    sma50 = ratio.rolling(50).mean()
    sma200 = ratio.rolling(200).mean()
    if len(ratio) >= 200 and pd.notna(sma200.iloc[-1]) and pd.notna(sma50.iloc[-1]):
        ratio_now = float(ratio.iloc[-1])
        sma50_now = float(sma50.iloc[-1])
        sma200_now = float(sma200.iloc[-1])
        spread_pct = (sma50_now / sma200_now - 1) * 100
        breadth_label = "Broadening" if ratio_now > sma200_now else "Narrowing"
        beta_label = "Beta: Full" if sma50_now >= sma200_now else "Beta: Cut 25%"
        detail = f"RSP/SPY {ratio_now:.5f}"
        if len(ratio) >= 21:
            chg20 = float((ratio.iloc[-1] / ratio.iloc[-21] - 1) * 100)
            detail += f" · 20-day {chg20:+.2f}%"
        st.markdown(f"""
<div style="font-family:Georgia,serif;border-top:1px solid #c5cdd4;border-bottom:1px solid #c5cdd4;padding:10px 4px;margin:0 0 12px;text-align:center;">
  <div style="font-size:11px;letter-spacing:1.5px;color:#5e6b75;text-transform:uppercase;">Market Breadth</div>
  <div style="font-size:20px;font-weight:700;color:#1a1f24;margin-top:2px;">{breadth_label}</div>
  <div style="font-size:13px;color:#1a1f24;margin-top:2px;">50-200 spread: {spread_pct:+.2f}% · {beta_label}</div>
  <div style="font-size:12px;color:#5e6b75;margin-top:2px;">{detail}</div>
</div>
""", unsafe_allow_html=True)
    else:
        st.caption("Market breadth: temporarily unavailable.")
except Exception:
    st.caption("Market breadth: temporarily unavailable.")

try:
    vix = yf.download("^VIX", period="40d", progress=False, auto_adjust=False)
    vix_close = _yf_series(vix, "Close")
    if len(vix_close) >= 20:
        vix_now = float(vix_close.iloc[-1])
        vix_ma = float(vix_close.rolling(20).mean().iloc[-1])
        daily_move = vix_now / 16.0
        trend = "Rising" if vix_now > vix_ma else "Falling"
        st.markdown(f"""
<div style="font-family:Georgia,serif;border-top:1px solid #c5cdd4;border-bottom:1px solid #c5cdd4;padding:10px 4px;margin:0 0 12px;text-align:center;">
  <div style="font-size:11px;letter-spacing:1.5px;color:#5e6b75;text-transform:uppercase;">VIX Regime</div>
  <div style="font-size:22px;font-weight:700;color:#1a1f24;margin-top:2px;">VIX {vix_now:.1f} · ±{daily_move:.2f}% daily move</div>
  <div style="font-size:12px;color:#5e6b75;margin-top:2px;">20-day avg {vix_ma:.1f} · {trend}</div>
  <div style="font-size:12px;color:#5e6b75;margin-top:2px;">Moves inside ±{daily_move:.2f}% are mostly noise; moves beyond it are signal.</div>
</div>
""", unsafe_allow_html=True)
    else:
        st.caption("VIX regime: temporarily unavailable.")
except Exception:
    st.caption("VIX regime: temporarily unavailable.")

try:
    qqq = yf.download("QQQ", period="5y", progress=False, auto_adjust=False)
    qqq_close = _yf_series(qqq, "Close")
    qqq_high = _yf_series(qqq, "High")
    if len(qqq_close) and len(qqq_high):
        qqq_now = float(qqq_close.iloc[-1])
        peak_high = float(qqq_high.max())
        pct_off = (qqq_now / peak_high - 1) * 100
        if pct_off >= -5:
            throttle = "~0.3%/wk target"
            throttle_note = "Near highs · wider cushion"
        elif pct_off <= -20:
            throttle = "~0.5%+/wk target"
            throttle_note = "Deep drawdown · lean up"
        else:
            throttle = "~0.4%/wk baseline"
            throttle_note = "Mid-range · standard ladder"
        sma_line = ""
        if len(qqq_close) >= 200:
            qqq_sma200 = float(qqq_close.rolling(200).mean().iloc[-1])
            vs_sma = "above" if qqq_now >= qqq_sma200 else "below"
            sma_line = f'<div style="font-size:12px;color:#5e6b75;margin-top:2px;">200-day SMA ${qqq_sma200:,.2f} · close {vs_sma}</div>'
        st.markdown(f"""
<div style="font-family:Georgia,serif;border-top:1px solid #c5cdd4;border-bottom:1px solid #c5cdd4;padding:10px 4px;margin:0 0 12px;text-align:center;">
  <div style="font-size:11px;letter-spacing:1.5px;color:#5e6b75;text-transform:uppercase;">Regime Throttle</div>
  <div style="font-size:20px;font-weight:700;color:#1a1f24;margin-top:2px;">{throttle}</div>
  <div style="font-size:13px;color:#1a1f24;margin-top:2px;">{throttle_note}</div>
  <div style="font-size:12px;color:#5e6b75;margin-top:2px;">QQQ ${qqq_now:,.2f} · peak ${peak_high:,.2f} · {pct_off:+.1f}% off high</div>
  {sma_line}
</div>
""", unsafe_allow_html=True)
    else:
        st.caption("Regime throttle: temporarily unavailable.")
except Exception:
    st.caption("Regime throttle: temporarily unavailable.")

try:
    headers = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"}
    r = requests.get("https://production.dataviz.cnn.io/index/fearandgreed/graphdata", headers=headers, timeout=10)
    if r.status_code == 200:
        data = r.json()
        score = data.get("fear_and_greed", {}).get("score")
        rating = data.get("fear_and_greed", {}).get("rating", "").title()
        if score is not None:
            # Semicircle gauge: 0 = left (fear), 100 = right (greed). Inline SVG renders on iPhone.
            gauge_score = max(0.0, min(100.0, float(score)))
            needle_deg = -90.0 + (gauge_score / 100.0) * 180.0
            if gauge_score < 25:
                gauge_color = "#c0392b"
            elif gauge_score < 45:
                gauge_color = "#d35400"
            elif gauge_score < 55:
                gauge_color = "#7f8c8d"
            elif gauge_score < 75:
                gauge_color = "#27ae60"
            else:
                gauge_color = "#1e8449"
            st.markdown(f"""
<div style="font-family:Georgia,serif;border-top:1px solid #c5cdd4;border-bottom:1px solid #c5cdd4;padding:10px 4px;margin:0 0 14px;text-align:center;">
  <div style="font-size:11px;letter-spacing:1.5px;color:#5e6b75;text-transform:uppercase;">Fear &amp; Greed</div>
  <div style="margin-top:6px;line-height:0;">
    <svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 120 72" width="84" height="50" role="img" aria-label="Fear and Greed gauge">
      <path d="M12 60 A48 48 0 0 1 108 60" fill="none" stroke="#e6eaee" stroke-width="10" stroke-linecap="round"/>
      <path d="M12 60 A48 48 0 0 1 36.2 20.5" fill="none" stroke="#c0392b" stroke-width="10" stroke-linecap="butt"/>
      <path d="M36.2 20.5 A48 48 0 0 1 60 12" fill="none" stroke="#e67e22" stroke-width="10"/>
      <path d="M60 12 A48 48 0 0 1 83.8 20.5" fill="none" stroke="#95a5a6" stroke-width="10"/>
      <path d="M83.8 20.5 A48 48 0 0 1 108 60" fill="none" stroke="#27ae60" stroke-width="10" stroke-linecap="round"/>
      <g transform="rotate({needle_deg:.1f} 60 60)">
        <line x1="60" y1="60" x2="60" y2="22" stroke="#1a1f24" stroke-width="2.4" stroke-linecap="round"/>
      </g>
      <circle cx="60" cy="60" r="4.2" fill="{gauge_color}"/>
    </svg>
  </div>
  <div style="font-size:22px;font-weight:700;color:#1a1f24;margin-top:6px;">{score:.0f} · {rating}</div>
</div>
""", unsafe_allow_html=True)
    else:
        st.caption("Fear & Greed: temporarily unavailable.")
except Exception:
    st.caption("Fear & Greed: temporarily unavailable.")

ladder_exp = _ladder_weekly_expiration(today)
ladder_dte = (ladder_exp - today).days
weekly_window = _weekly_expirations_in_dte_window(today, 28, 45)
weekly_bits = " · ".join(
    f"{exp.strftime('%b %-d')} ({dte}d)" for exp, dte in weekly_window
) or "none listed"
st.markdown(f"""
<div style="font-family:Georgia,serif;border-top:1px solid #c5cdd4;border-bottom:1px solid #c5cdd4;padding:8px 4px;margin:0 0 16px;text-align:center;">
  <div style="font-size:11px;letter-spacing:1.5px;color:#5e6b75;text-transform:uppercase;">Target Expirations</div>
  <div style="font-size:18px;font-weight:700;color:#1a1f24;margin-top:2px;">{ladder_exp.strftime('%a, %b %-d')} · {ladder_dte} DTE</div>
  <div style="font-size:13px;color:#1a1f24;margin-top:2px;">Weekly expiration · 4-week cash ladder</div>
  <div style="font-size:12px;color:#5e6b75;margin-top:2px;">Weekly expirations (28–45 DTE): {weekly_bits}</div>
</div>
""", unsafe_allow_html=True)

st.markdown("""
<style>
div[data-testid="stHorizontalBlock"]:has(.weekly-calc-label) {
  border-top: 1px solid #c5cdd4;
  border-bottom: 1px solid #c5cdd4;
  padding: 10px 0 12px;
  margin: 0 0 4px;
  align-items: flex-start;
  flex-wrap: nowrap !important;
  gap: 0.4rem;
}
div[data-testid="stHorizontalBlock"]:has(.weekly-calc-label) [data-testid="stVerticalBlock"] {
  gap: 0.35rem;
}
div[data-testid="stHorizontalBlock"]:has(.weekly-calc-label) [data-testid="stMarkdownContainer"] {
  margin-bottom: 0 !important;
}
div[data-testid="stHorizontalBlock"]:has(.weekly-calc-label) [data-testid="stMarkdownContainer"] p {
  margin: 0;
}
@media (max-width: 740px) {
  div[data-testid="stHorizontalBlock"]:has(.weekly-calc-label) {
    flex-wrap: wrap !important;
    align-items: stretch;
  }
}
.weekly-calc-label {
  font-family: Georgia, serif;
  font-size: 11px;
  letter-spacing: 0.4px;
  color: #5e6b75;
  text-transform: uppercase;
  margin: 0;
  height: 17.6px;
  line-height: 17.6px;
  white-space: nowrap;
  padding-left: 2px;
}
.weekly-calc-value {
  font-family: Georgia, serif;
  font-size: 20px;
  font-weight: 700;
  color: #1a1f24;
  height: 40px;
  line-height: 40px;
  margin: 0;
  padding-left: 2px;
  display: flex;
  align-items: center;
}
.weekly-calc-caption {
  font-family: Georgia, serif;
  font-size: 12px;
  color: #5e6b75;
  text-align: center;
  margin: 0 0 16px;
}
</style>
<div style="font-family:Georgia,serif;text-align:center;margin:2px 0 6px;">
  <div style="font-size:11px;letter-spacing:1.5px;color:#5e6b75;text-transform:uppercase;">Weekly Return Calculator</div>
</div>
""", unsafe_allow_html=True)

upcoming = _upcoming_weekly_expirations(today, count=12, max_dte=84)
if not upcoming:
    upcoming = [(ladder_exp, max(ladder_dte, 1))]
choice_labels = [_expiration_choice_label(exp, dte) for exp, dte in upcoming]
default_idx = 0
for i, (exp, _dte) in enumerate(upcoming):
    if exp == ladder_exp:
        default_idx = i
        break

calc_cols = st.columns([1.1, 1.0, 1.5, 0.95, 1.05])
with calc_cols[0]:
    st.markdown('<div class="weekly-calc-label">Money Risked ($)</div>', unsafe_allow_html=True)
    money_risked = st.number_input(
        "Money Risked ($)", min_value=1.0, value=25000.0, step=500.0,
        key="calc_money_risked", label_visibility="collapsed",
    )
with calc_cols[1]:
    st.markdown('<div class="weekly-calc-label">Premium ($)</div>', unsafe_allow_html=True)
    premium = st.number_input(
        "Premium ($)", min_value=0.0, value=400.0, step=10.0,
        key="calc_premium", label_visibility="collapsed",
    )
with calc_cols[2]:
    st.markdown('<div class="weekly-calc-label">Expiration</div>', unsafe_allow_html=True)
    chosen_label = st.selectbox(
        "Expiration", choice_labels, index=default_idx,
        key="calc_expiration", label_visibility="collapsed",
    )

chosen_dte = upcoming[choice_labels.index(chosen_label)][1] if chosen_label in choice_labels else 0
weeks = chosen_dte / 7.0 if chosen_dte else 0.0
if money_risked > 0 and chosen_dte > 0:
    total_pct = premium / money_risked * 100
    pct_per_week = (premium / money_risked) / (chosen_dte / 7.0) * 100
    annual_pace = pct_per_week * 52
    pct_week_txt = f"{pct_per_week:.2f}%"
    annual_txt = f"{annual_pace:.1f}%"
    caption = f"Total return {total_pct:.2f}% · {weeks:.2f} weeks ({chosen_dte} DTE)"
else:
    pct_week_txt = "—"
    annual_txt = "—"
    caption = "Enter money risked and a future weekly expiration to calculate pace."

with calc_cols[3]:
    st.markdown('<div class="weekly-calc-label">% / Week</div>', unsafe_allow_html=True)
    st.markdown(f'<div class="weekly-calc-value">{pct_week_txt}</div>', unsafe_allow_html=True)
with calc_cols[4]:
    st.markdown('<div class="weekly-calc-label">Annual Pace (×52)</div>', unsafe_allow_html=True)
    st.markdown(f'<div class="weekly-calc-value">{annual_txt}</div>', unsafe_allow_html=True)
st.markdown(f'<div class="weekly-calc-caption">{caption}</div>', unsafe_allow_html=True)

st.markdown("""
<div style="font-family:Georgia,serif;border-top:2px solid #1a1f24;border-bottom:1px solid #1a1f24;padding:8px 4px;margin:8px 0 12px;text-align:center;">
  <div style="font-size:13px;letter-spacing:1px;color:#1a1f24;text-transform:uppercase;font-weight:600;">ProbEdge vs SPY</div>
</div>
""", unsafe_allow_html=True)

PERF_SHEET_ID = "12fMiQ_jm8u-QrctfrkXiw1JDbMNyvIX1oTxR_8BnjkQ"
PERF_TAB_GID = "1080231981"  # "ProbEdge vs SPY" tab, refreshed from the Trade Journal after the close


@st.cache_data(ttl=900, show_spinner=False)
def load_perf_tab():
    """Read the 'ProbEdge vs SPY' tab (money-risked returns) from the Investments sheet."""
    url = f"https://docs.google.com/spreadsheets/d/{PERF_SHEET_ID}/export?format=csv&gid={PERF_TAB_GID}"
    raw = pd.read_csv(url, header=None, dtype=str, keep_default_na=False)
    grid = raw.fillna("").astype(str).values.tolist()

    def num(x):
        try:
            return float(str(x).replace("$", "").replace(",", "").replace("%", "").strip())
        except Exception:
            return None

    net_pl, as_of = None, None
    hz_hdr = daily_hdr = None
    for i, r in enumerate(grid):
        key = r[0].strip() if r else ""
        if key == "Realized net P/L" and len(r) > 1:
            net_pl = num(r[1])
        elif key == "As of" and len(r) > 1:
            as_of = r[1].strip()
        elif key == "Horizon" and hz_hdr is None:
            hz_hdr = i
        elif key == "date" and daily_hdr is None:
            daily_hdr = i

    horizons = {}
    if hz_hdr is not None:
        cols = [c.strip() for c in grid[hz_hdr]]
        for r in grid[hz_hdr + 1:]:
            if not r or not r[0].strip():
                break
            rec = dict(zip(cols, [c.strip() for c in r]))
            horizons[rec.get("Horizon", "")] = rec

    daily = pd.DataFrame()
    if daily_hdr is not None:
        cols = [c.strip() for c in grid[daily_hdr]]
        body = [r for r in grid[daily_hdr + 1:] if r and r[0].strip()]
        daily = pd.DataFrame(body, columns=cols[:len(body[0])] if body else cols)
        if not daily.empty:
            daily["date"] = pd.to_datetime(daily["date"], errors="coerce")
            for c in cols[1:]:
                if c in daily.columns:
                    daily[c] = pd.to_numeric(daily[c], errors="coerce")
            daily = daily.dropna(subset=["date"]).set_index("date").sort_index()
    avg_money_risked = None
    realized_pct = None
    sheet_pct = None
    # Since-start horizon rows already store Avg money risked $ with $ and commas; num() parses those.
    for rec in horizons.values():
        note = str(rec.get("Note", "")).lower()
        if note.startswith("since start"):
            avg_money_risked = num(rec.get("Avg money risked $", ""))
            sheet_pct = num(rec.get("ProbEdge % (money risked)", ""))
            if avg_money_risked:
                break
    if not avg_money_risked and daily_hdr is not None:
        # Daily dollar columns keep thousands separators, so parse them from the raw grid.
        cols = [c.strip() for c in grid[daily_hdr]]
        if "avg_money_risked_since_start" in cols:
            idx = cols.index("avg_money_risked_since_start")
            for r in reversed(grid[daily_hdr + 1:]):
                if r and r[0].strip() and len(r) > idx:
                    avg_money_risked = num(r[idx])
                    if avg_money_risked:
                        break
    if net_pl is not None and avg_money_risked:
        realized_pct = net_pl / avg_money_risked * 100
    elif sheet_pct is not None:
        realized_pct = sheet_pct
    elif daily is not None and not daily.empty and "cum_return_pct_money_risked" in daily.columns:
        pct_series = daily["cum_return_pct_money_risked"].dropna()
        if len(pct_series):
            realized_pct = float(pct_series.iloc[-1])
    return {
        "net_pl": net_pl,
        "as_of": as_of,
        "horizons": horizons,
        "daily": daily,
        "avg_money_risked": avg_money_risked,
        "realized_pct": realized_pct,
    }


perf = None
try:
    perf = load_perf_tab()
except Exception:
    perf = None

if perf and perf.get("net_pl") is not None:
    pct_html = ""
    if perf.get("realized_pct") is not None:
        pct_html = f' · <b>{perf["realized_pct"]:+.2f}%</b> of money risked'
    st.markdown(f'<div style="font-family:Georgia,serif;font-size:13px;color:#1a1f24;text-align:center;margin:4px 0 8px;">Realized net P/L from Trade Journal: <b>${perf["net_pl"]:,.2f}</b>{pct_html}</div>', unsafe_allow_html=True)
else:
    st.caption("Realized net P/L from Trade Journal: temporarily unavailable.")

spy_data = yf.download("SPY", period="max", progress=False, auto_adjust=True)  # full dividend-adjusted history for 5Y-25Y chart ranges
if spy_data is None or spy_data.empty:
    st.info("SPY data temporarily unavailable.")
elif not perf or not perf.get("horizons"):
    st.info("ProbEdge performance data temporarily unavailable.")
else:
    spy = spy_data["Close"].squeeze().dropna()
    hz_rows = perf["horizons"]
    # True windows: look back exactly N trading days (iloc[-1 - N]).
    horizons = [("1W", "1 Week", 5), ("1M", "1 Month", 21), ("3M", "3 Months", 63), ("6M", "6 Months", 126), ("1Y", "1 Year", 252)]
    rows = []
    notes = []
    avg_vals = []  # (ProbEdge, SPY, Delta) unrounded, for the Average row
    since_start_counted = False
    since_start_skipped = False
    for key, label, days in horizons:
        rec = hz_rows.get(key)
        spy_live = (spy.iloc[-1] / spy.iloc[-1 - days] - 1) * 100 if len(spy) > days else None
        pe = None
        if rec is not None:
            try:
                pe = float(rec.get("ProbEdge % (money risked)", ""))
            except Exception:
                pe = None
        if pe is None:
            rows.append({"Horizon": label, "ProbEdge": "n/a", "SPY": f"{spy_live:+.1f}" if spy_live is not None else "n/a", "Delta": "n/a"})
            continue
        # Unrounded ProbEdge: realized P/L / average money risked, when the tab has both.
        try:
            pl_usd = float(rec.get("Realized P/L $", ""))
            risk_usd = float(rec.get("Avg money risked $", ""))
            if risk_usd:
                pe = pl_usd / risk_usd * 100
        except Exception:
            pass
        since_start = rec.get("Note", "").lower().startswith("since start")
        if since_start:
            try:
                spy_cmp = float(rec.get("SPY %", ""))
            except Exception:
                spy_cmp = None
            tag = " (since start)"
            notes.append(f"{label}: since start, window begins before Trade Journal history.")
        else:
            spy_cmp = spy_live
            tag = ""
        delta = pe - spy_cmp if spy_cmp is not None else None
        rows.append({
            "Horizon": label,
            "ProbEdge": f"{pe:+.1f}{tag}",
            "SPY": (f"{spy_cmp:+.1f}{tag}" if spy_cmp is not None else "n/a"),
            "Delta": (f"{delta:+.1f}{tag}" if delta is not None else "n/a"),
        })
        if delta is not None:
            if since_start and since_start_counted:
                since_start_skipped = True  # same since-start result shown on two rows: count it once
            else:
                avg_vals.append((pe, spy_cmp, delta))
                if since_start:
                    since_start_counted = True

    if avg_vals:
        n_avg = len(avg_vals)
        avg_pe = sum(v[0] for v in avg_vals) / n_avg
        avg_spy = sum(v[1] for v in avg_vals) / n_avg
        avg_delta = sum(v[2] for v in avg_vals) / n_avg
        rows.append({
            "Horizon": "Average (since start counted once)" if since_start_skipped else "Average",
            "ProbEdge": f"{avg_pe:+.1f}",
            "SPY": f"{avg_spy:+.1f}",
            "Delta": f"{avg_delta:+.1f}",
        })

    st.markdown('<div style="font-family:Georgia,serif;font-size:12px;color:#5e6b75;margin:2px 0 6px;text-align:center;">Returns on money risked (Trade Journal Risk $). Delta = ProbEdge return minus SPY return (points). Positive = outperformance.</div>', unsafe_allow_html=True)
    st.dataframe(pd.DataFrame(rows), hide_index=True, use_container_width=True,
                 column_config={"Horizon": st.column_config.TextColumn("Horizon", width="medium")})
    for n in notes:
        st.markdown(f'<div style="font-family:Georgia,serif;font-size:11.5px;color:#5e6b75;text-align:center;">{n}</div>', unsafe_allow_html=True)

    daily = perf.get("daily")
    # Fixed chart ranges (trading-day lookbacks, same convention as the horizon table). No interactive zoom or pan.
    chart_ranges = [("1W", 5), ("1M", 21), ("3M", 63), ("6M", 126), ("1Y", 252), ("5Y", 1260), ("10Y", 2520), ("25Y", 6300)]
    range_keys = [k for k, _ in chart_ranges]
    sel = st.segmented_control("Chart range", range_keys, default="1Y", key="pe_chart_range", label_visibility="collapsed") or "1Y"
    n_back = dict(chart_ranges)[sel]
    end_dt = spy.index[-1]
    if len(spy) > n_back:
        range_start = spy.index[-1 - n_back]
        range_limited = False
    else:
        range_start = spy.index[0]
        range_limited = True
    spy_r = spy[spy.index >= range_start]
    fig = go.Figure()
    fig.add_trace(go.Scatter(x=spy_r.index, y=(spy_r / spy_r.iloc[0] - 1) * 100, name="SPY", line=dict(color="#5e6b75", width=1.5),
                             hoverinfo="skip"))
    chart_note = ""
    if daily is not None and not daily.empty and "cum_return_pct_money_risked" in daily.columns:
        pe = daily["cum_return_pct_money_risked"].dropna()
        pe_start = pe.index[0]
        if range_start >= pe_start:
            # Both series exist at the range start: rebase both to the range start.
            prior = pe[pe.index <= range_start]
            base_pe = float(prior.iloc[-1]) if len(prior) else float(pe.iloc[0])
            pe_r = pe[pe.index >= range_start]
            fig.add_trace(go.Scatter(x=pe_r.index, y=((1 + pe_r / 100) / (1 + base_pe / 100) - 1) * 100,
                                     name="ProbEdge (money risked)", line=dict(color="#00c853", width=2), hoverinfo="skip"))
            chart_note = f"{sel}: both lines rebased to 0 at the {range_start:%b %-d, %Y} close."
        else:
            # Range starts before ProbEdge history: SPY rebased to the range start; ProbEdge starts at 0 on its own first day.
            fig.add_trace(go.Scatter(x=pe.index, y=pe.values, name="ProbEdge (money risked)", line=dict(color="#00c853", width=2), hoverinfo="skip"))
            chart_note = (f"{sel}: SPY rebased to 0 at the {range_start:%b %-d, %Y} close. ProbEdge history starts "
                          f"{pe_start:%b %-d, %Y}, so it is shown only from then, starting at 0 on its own basis.")
    if range_limited:
        chart_note += f" SPY history begins {spy.index[0]:%b %-d, %Y}."
    fig.update_layout(height=340, margin=dict(l=8, r=8, t=8, b=8), legend=dict(orientation="h", y=1.02), yaxis_title="Return (pts)",
                      plot_bgcolor="#ffffff", paper_bgcolor="#ffffff", font=dict(family="Georgia, serif"), dragmode=False)
    fig.update_xaxes(fixedrange=True)
    fig.update_yaxes(fixedrange=True)
    st.plotly_chart(fig, use_container_width=True,
                    config={"staticPlot": True, "displayModeBar": False, "scrollZoom": False, "doubleClick": False, "showTips": False})
    if chart_note:
        st.markdown(f'<div style="font-family:Georgia,serif;font-size:11.5px;color:#5e6b75;text-align:center;">{chart_note}</div>', unsafe_allow_html=True)

st.caption("ProbEdge returns are realized P/L divided by average money risked, from the Investments Trade Journal. Updated after the close." + (f" Data as of: {perf['as_of']}." if perf and perf.get("as_of") else ""))

with st.expander("Research studies", expanded=False):
    st.markdown("**MA Cross Study** and **Crash Dip-Buy Study** remain available here.")

st.markdown('<div style="text-align:center;color:#5e6b75;font-size:11px;margin-top:1.5rem;font-family:Georgia,serif;border-top:1px solid #c5cdd4;padding-top:8px;">ProbEdge · Research only, not investment advice.</div>', unsafe_allow_html=True)
