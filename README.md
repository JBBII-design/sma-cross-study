---
title: 50/200 SMA Cross Study
emoji: 📈
colorFrom: blue
colorTo: indigo
sdk: docker
app_port: 8501
pinned: false
---

# 50/200 SMA Cross Study

A small personal research tool (Streamlit). Pick a ticker, a cross type
(golden, death or both) and how many recent events to show. The app finds the
50-day / 200-day moving-average crosses and shows a table of the forward
3-month, 6-month, 1-year and 2-year price returns and the max drawdown
(within the 2-year window after each cross). You can download the table as an image.

A dash (—) means that time window hasn't finished yet.

Price data comes from Yahoo Finance through `yfinance` and is cached for 1 day.

Personal research only. Not investment advice.

## Run locally

```bash
pip install -r requirements.txt
streamlit run app.py
```
