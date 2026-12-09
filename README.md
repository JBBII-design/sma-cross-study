# SMA Cross Study

Personal research tool (Streamlit). Pick a ticker, cross type (golden, death or both) and number of recent events ("All" by default;
recent events. It finds the 50/200-day SMA crosses and shows forward price returns at 30d / 90d / 180d /
1Y / 3Y / 5Y / 10Y (21/63/126/252/756/1260/2520 trading days) plus max drawdown in the 5 years after the cross,
with Average, Trimmed Average (drops highest and lowest per horizon) and % Positive rows.
"Download table as PNG" saves a share-ready image. A dash means that window hasn't finished yet.

Data: Yahoo Finance via `yfinance` (cached 1 day). Research only, not investment advice. No trading.

## Run locally
```bash
pip install -r requirements.txt
streamlit run app.py
```
