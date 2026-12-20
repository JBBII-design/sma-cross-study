import streamlit as st
from datetime import date, timedelta

st.set_page_config(page_title="Prob Edge", layout="centered")

today = date.today()
d28 = today + timedelta(days=28)
d45 = today + timedelta(days=45)

st.markdown(f"""
<div style="font-family:Georgia,serif;border-top:2px solid #1a1f24;border-bottom:2px solid #1a1f24;padding:12px 4px;text-align:center;">
  <div style="font-size:11px;letter-spacing:2px;color:#5e6b75;text-transform:uppercase;">Prob Edge · Target Expirations</div>
  <div style="font-size:26px;font-weight:700;color:#1a1f24;margin-top:4px;">{d28.strftime('%B %-d')} – {d45.strftime('%B %-d, %Y')}</div>
  <div style="font-size:13px;color:#5e6b75;margin-top:4px;">28–45 DTE window</div>
</div>
""", unsafe_allow_html=True)

st.title("Prob Edge")
st.info("Performance vs SPY is the main view. The full site is being restored.")
st.caption("Research only, not investment advice.")
