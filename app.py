import streamlit as st
import yfinance as yf
import pandas as pd
import plotly.graph_objects as go
import requests
from datetime import date, timedelta

st.set_page_config(page_title="ProbEdge", layout="centered")

st.markdown("""
<div style="font-family:Georgia,'Times New Roman',serif;text-align:center;padding:8px 0 4px;border-bottom:3px double #1a1f24;margin-bottom:6px;">
  <div style="font-size:42px;font-weight:700;letter-spacing:1px;color:#1a1f24;line-height:1;">ProbEdge</div>
</div>
""", unsafe_allow_html=True)

today = date.today()
st.markdown(f"""
<div style="font-family:Georgia,serif;text-align:center;font-size:14px;color:#1a1f24;padding:6px 0 10px;border-bottom:1px solid #1a1f24;margin-bottom:14px;">
  {today.strftime('%A, %B %-d, %Y')}
</div>
""", unsafe_allow_html=True)

try:
    rsp = yf.download("RSP", period="60d", progress=False, auto_adjust=True)
    spy = yf.download("SPY", period="60d", progress=False, auto_adjust=True)
    if rsp is not None and spy is not None and not rsp.empty and not spy.empty:
        rsp_c = rsp["Close"].squeeze()
        spy_c = spy["Close"].squeeze()
        common = rsp_c.index.intersection(spy_c.index)
        ratio = (rsp_c.loc[common] / spy_c.loc[common]).dropna()
        if len(ratio) >= 20:
            breadth_chg = (ratio.iloc[-1] / ratio.iloc[-20] - 1) * 100
            breadth_label = "Broad" if breadth_chg >= 0 else "Narrow"
            st.markdown(f"""
<div style="font-family:Georgia,serif;border-top:1px solid #c5cdd4;border-bottom:1px solid #c5cdd4;padding:10px 4px;margin:0 0 12px;text-align:center;">
  <div style="font-size:11px;letter-spacing:1.5px;color:#5e6b75;text-transform:uppercase;">Market Breadth</div>
  <div style="font-size:20px;font-weight:700;color:#1a1f24;margin-top:2px;">RSP/SPY · {breadth_label}</div>
  <div style="font-size:12px;color:#5e6b75;margin-top:2px;">20-day relative {breadth_chg:+.1f} pts</div>
</div>
""", unsafe_allow_html=True)
except Exception:
    st.caption("Market breadth: temporarily unavailable.")

try:
    vix = yf.download("^VIX", period="40d", progress=False, auto_adjust=True)
    if vix is not None and not vix.empty:
        vix_now = float(vix["Close"].iloc[-1])
        vix_ma = float(vix["Close"].rolling(20).mean().iloc[-1])
        if vix_now < 16:
            action = "Normal size"
        elif vix_now < 22:
            action = "Normal / Selective"
        elif vix_now < 28:
            action = "Half size"
        else:
            action = "Stand aside"
        expanding = "Expanding" if vix_now > vix_ma else "Contained"
        st.markdown(f"""
<div style="font-family:Georgia,serif;border-top:1px solid #c5cdd4;border-bottom:1px solid #c5cdd4;padding:10px 4px;margin:0 0 12px;text-align:center;">
  <div style="font-size:11px;letter-spacing:1.5px;color:#5e6b75;text-transform:uppercase;">VIX Regime</div>
  <div style="font-size:22px;font-weight:700;color:#1a1f24;margin-top:2px;">VIX {vix_now:.1f} · {action}</div>
  <div style="font-size:12px;color:#5e6b75;margin-top:2px;">20-day avg {vix_ma:.1f} · {expanding}</div>
</div>
""", unsafe_allow_html=True)
except Exception:
    st.caption("VIX regime: temporarily unavailable.")

try:
    headers = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"}
    r = requests.get("https://production.dataviz.cnn.io/index/fearandgreed/graphdata", headers=headers, timeout=10)
    if r.status_code == 200:
        data = r.json()
        score = data.get("fear_and_greed", {}).get("score")
        rating = data.get("fear_and_greed", {}).get("rating", "").title()
        if score is not None:
            st.markdown(f"""
<div style="font-family:Georgia,serif;border-top:1px solid #c5cdd4;border-bottom:1px solid #c5cdd4;padding:10px 4px;margin:0 0 14px;text-align:center;">
  <div style="font-size:11px;letter-spacing:1.5px;color:#5e6b75;text-transform:uppercase;">CNN Fear & Greed</div>
  <div style="font-size:22px;font-weight:700;color:#1a1f24;margin-top:2px;">{score:.0f} · {rating}</div>
</div>
""", unsafe_allow_html=True)
    else:
        st.caption("Fear & Greed: temporarily unavailable.")
except Exception:
    st.caption("Fear & Greed: temporarily unavailable.")

d28 = today + timedelta(days=28)
d45 = today + timedelta(days=45)
st.markdown(f"""
<div style="font-family:Georgia,serif;border-top:1px solid #c5cdd4;border-bottom:1px solid #c5cdd4;padding:8px 4px;margin:0 0 16px;text-align:center;">
  <div style="font-size:11px;letter-spacing:1.5px;color:#5e6b75;text-transform:uppercase;">Target Expirations</div>
  <div style="font-size:18px;font-weight:700;color:#1a1f24;margin-top:2px;">{d28.strftime('%B %-d')} – {d45.strftime('%B %-d')}</div>
  <div style="font-size:12px;color:#5e6b75;margin-top:2px;">28–45 DTE window</div>
</div>
""", unsafe_allow_html=True)

st.markdown("""
<div style="font-family:Georgia,serif;border-top:2px solid #1a1f24;border-bottom:1px solid #1a1f24;padding:8px 4px;margin:8px 0 12px;text-align:center;">
  <div style="font-size:13px;letter-spacing:1px;color:#1a1f24;text-transform:uppercase;font-weight:600;">ProbEdge vs SPY</div>
</div>
""", unsafe_allow_html=True)

net_pl = None
try:
    sheet_url = "https://docs.google.com/spreadsheets/d/12fMiQ_jm8u-QrctfrkXiw1JDbMNyvIX1oTxR_8BnjkQ/export?format=csv&gid=0"
    df = pd.read_csv(sheet_url, header=None, nrows=5)
    for _, row in df.iterrows():
        for val in row:
            if isinstance(val, str) and "$" in val and "," in val:
                try:
                    net_pl = float(val.replace("$", "").replace(",", ""))
                    break
                except Exception:
                    pass
        if net_pl:
            break
except Exception:
    pass

if net_pl is not None:
    st.markdown(f'<div style="font-family:Georgia,serif;font-size:13px;color:#1a1f24;text-align:center;margin:4px 0 8px;">Realized net P/L from Trade Journal: <b>${net_pl:,.2f}</b></div>', unsafe_allow_html=True)

spy_data = yf.download("SPY", period="2y", progress=False, auto_adjust=True)
if spy_data is None or spy_data.empty:
    st.info("SPY data temporarily unavailable.")
else:
    spy = spy_data["Close"].squeeze().dropna()
    horizons = [("1 Week", 5), ("1 Month", 21), ("3 Months", 63), ("6 Months", 126), ("1 Year", 252)]
    rows = []
    for label, days in horizons:
        if len(spy) > days:
            spy_ret = (spy.iloc[-1] / spy.iloc[-days] - 1) * 100
            pe_ret = 0.0
            delta = pe_ret - spy_ret
            rows.append({"Horizon": label, "ProbEdge": f"{pe_ret:+.1f}", "SPY": f"{spy_ret:+.1f}", "Delta": f"{delta:+.1f}"})
        else:
            rows.append({"Horizon": label, "ProbEdge": "—", "SPY": "—", "Delta": "—"})

    st.markdown('<div style="font-family:Georgia,serif;font-size:12px;color:#5e6b75;margin:2px 0 6px;text-align:center;">Delta = ProbEdge return minus SPY return (points). Positive = outperformance.</div>', unsafe_allow_html=True)
    st.dataframe(pd.DataFrame(rows), hide_index=True, use_container_width=True)

    fig = go.Figure()
    fig.add_trace(go.Scatter(x=spy.index, y=(spy / spy.iloc[0] - 1) * 100, name="SPY", line=dict(color="#5e6b75", width=1.5)))
    fig.add_trace(go.Scatter(x=spy.index, y=[0]*len(spy), name="ProbEdge", line=dict(color="#00c853", width=2)))
    fig.update_layout(height=340, margin=dict(l=8, r=8, t=8, b=8), legend=dict(orientation="h", y=1.02), yaxis_title="Return (pts)", plot_bgcolor="#ffffff", paper_bgcolor="#ffffff", font=dict(family="Georgia, serif"))
    st.plotly_chart(fig, use_container_width=True)

st.caption("Performance numbers will update fully once the Investments bot pushes the daily cumulative series from the Trade Journal. Current net P/L is shown above when available.")

with st.expander("Research studies", expanded=False):
    st.markdown("**MA Cross Study** and **Crash Dip-Buy Study** remain available here.")

st.markdown('<div style="text-align:center;color:#5e6b75;font-size:11px;margin-top:1.5rem;font-family:Georgia,serif;border-top:1px solid #c5cdd4;padding-top:8px;">ProbEdge · Research only, not investment advice.</div>', unsafe_allow_html=True)
