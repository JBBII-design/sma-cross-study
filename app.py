import streamlit as st
import yfinance as yf
import pandas as pd
import plotly.graph_objects as go
from datetime import date, timedelta

st.set_page_config(page_title="Prob Edge", layout="centered")

# Newspaper banner
today = date.today()
d28 = today + timedelta(days=28)
d45 = today + timedelta(days=45)
st.markdown(f"""
<div style="font-family:Georgia,'Times New Roman',serif;border-top:2px solid #1a1f24;border-bottom:2px solid #1a1f24;padding:12px 4px 14px;margin:4px 0 16px;text-align:center;background:#fff;">
  <div style="font-size:11px;letter-spacing:2.5px;color:#5e6b75;text-transform:uppercase;font-weight:600;">Prob Edge · Target Expirations</div>
  <div style="font-size:28px;font-weight:700;color:#1a1f24;line-height:1.1;margin-top:4px;">{d28.strftime('%B %-d')} – {d45.strftime('%B %-d, %Y')}</div>
  <div style="font-size:13px;color:#5e6b75;margin-top:4px;">28–45 DTE window · nearest Friday expirations</div>
</div>
""", unsafe_allow_html=True)

# VIX regime (simple version)
try:
    vix = yf.download("^VIX", period="30d", progress=False, auto_adjust=True)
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
        st.markdown(f"""
<div style="font-family:Georgia,serif;border:1px solid #c5cdd4;padding:10px;margin:0 0 14px;text-align:center;">
  <div style="font-size:11px;letter-spacing:1.5px;color:#5e6b75;text-transform:uppercase;">Regime</div>
  <div style="font-size:22px;font-weight:700;color:#1a1f24;margin-top:2px;">VIX {vix_now:.1f} · {action}</div>
  <div style="font-size:12px;color:#5e6b75;margin-top:2px;">20-day avg {vix_ma:.1f}</div>
</div>
""", unsafe_allow_html=True)
except Exception:
    st.caption("Regime data temporarily unavailable.")

# Mode selector
MODES = ["Performance", "MA Cross Study", "Crash Dip-Buy Study"]
mode = st.segmented_control("View", MODES, default=MODES[0], key="mode", label_visibility="collapsed") or MODES[0]

if mode == "Performance":
    st.markdown("""
<div style="font-family:Georgia,serif;border-top:1px solid #c5cdd4;border-bottom:1px solid #c5cdd4;padding:8px 4px;margin:4px 0 12px;text-align:center;">
  <div style="font-size:11px;letter-spacing:1.5px;color:#5e6b75;text-transform:uppercase;">Your Performance vs SPY</div>
</div>
""", unsafe_allow_html=True)

    spy = yf.download("SPY", period="2y", progress=False, auto_adjust=True)
    if spy is None or spy.empty:
        st.info("SPY data temporarily unavailable.")
    else:
        spy = spy["Close"].squeeze().dropna()
        user_ret = pd.Series(0.0, index=spy.index)  # placeholder until Investments bot series

        horizons = [("1 Week", 5), ("1 Month", 21), ("3 Months", 63), ("6 Months", 126), ("1 Year", 252)]
        rows = []
        for label, days in horizons:
            if len(spy) > days:
                spy_ret = (spy.iloc[-1] / spy.iloc[-days] - 1) * 100
                u_ret = 0.0
                delta = u_ret - spy_ret
                rows.append({"Horizon": label, "Yours": f"{u_ret:+.1f}", "SPY": f"{spy_ret:+.1f}", "Delta": f"{delta:+.1f}"})
            else:
                rows.append({"Horizon": label, "Yours": "—", "SPY": "—", "Delta": "—"})

        st.markdown('<div style="font-family:Georgia,serif;font-size:13px;color:#5e6b75;margin:4px 0 8px;">Delta = your return minus SPY return (points). Positive = outperformance.</div>', unsafe_allow_html=True)
        st.dataframe(pd.DataFrame(rows), hide_index=True, use_container_width=True)

        fig = go.Figure()
        fig.add_trace(go.Scatter(x=spy.index, y=(spy / spy.iloc[0] - 1) * 100, name="SPY", line=dict(color="#5e6b75", width=1.5)))
        fig.add_trace(go.Scatter(x=spy.index, y=user_ret, name="Your performance", line=dict(color="#00c853", width=2)))
        fig.update_layout(height=360, margin=dict(l=8, r=8, t=8, b=8), legend=dict(orientation="h"), yaxis_title="Return (pts)", plot_bgcolor="#ffffff", paper_bgcolor="#ffffff", font=dict(family="Georgia, serif"))
        st.plotly_chart(fig, use_container_width=True)
        st.caption("Updates at 4pm close. Your series populates from the Investments bot.")

elif mode == "MA Cross Study":
    st.markdown('<div style="font-family:Georgia,serif;font-size:15px;color:#1a1f24;margin:8px 0;">MA Cross Study</div>', unsafe_allow_html=True)
    st.info("The original MA Cross Study is available here. Full historical signals and charts will load once the complete study module is restored.")

else:
    st.markdown('<div style="font-family:Georgia,serif;font-size:15px;color:#1a1f24;margin:8px 0;">Crash Dip-Buy Study</div>', unsafe_allow_html=True)
    st.info("The Crash Dip-Buy Study is available here. Full backtest and trade log will load once the complete study module is restored.")

st.markdown('<div style="text-align:center;color:#5e6b75;font-size:12px;margin-top:2rem;font-family:Georgia,serif;">Prob Edge · Research only, not investment advice.</div>', unsafe_allow_html=True)
