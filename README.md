# Prob Edge

Personal research tool (Streamlit), formerly "SMA Cross Study". Pick a ticker, a signal, a direction
(both / bullish / bearish) and how many recent signals to show ("All" by default).

Signals: 50/200 SMA (default), 20/50 SMA, 50/150-day SMA (≈10/30-week), Price crossing 200-day SMA, 12/26 EMA.

Output: a Signal Stats card (signals, win rate and median at 90d and 1Y, average and trimmed average at 1Y,
best/worst signal by 1Y, average max drawdown, days since last signal), an interactive Plotly price chart
with the moving averages and signal markers (1Y/5Y/10Y/Max buttons, log-scale toggle), and the Bilello-style
table of forward price returns at 30d / 90d / 180d / 1Y / 3Y / 5Y / 10Y (21/63/126/252/756/1260/2520 trading
days) plus max drawdown within 5 years of the signal, with Average, Trimmed Average and % Positive rows.
"Download table as PNG" saves a share-ready image. A dash means that window hasn't finished yet.

Logo: add `assets/logo.png` and it becomes the header logo and the browser-tab favicon automatically.
(Streamlit Community Cloud does not let apps set the iPhone/Android home-screen icon.)

Data: Yahoo Finance via `yfinance` (cached 1 day). Research only, not investment advice. No trading.

## Run locally
```bash
pip install -r requirements.txt
streamlit run app.py
```
