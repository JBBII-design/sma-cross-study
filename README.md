# Prob Edge

Personal research tool (Streamlit), formerly "SMA Cross Study". Pick a ticker, a signal, a direction
(Both / Above / Below) and how many recent signals to show ("All" by default). Direction labels follow the
signal: a 50/200 cross says "50-day SMA crosses above the 200-day SMA (golden)", and a price cross says
"price crosses above the 50-day SMA".

Signals: 50/200 SMA (default), Price crossing 50-day SMA, Price crossing 200-day SMA, 20/50 SMA,
50/150-day SMA (≈10/30-week), 12/26 EMA.

Output: a Signal Stats card (signals, win rate and median at 90d and 1Y, average and trimmed average at 1Y,
best/worst signal by 1Y, average max drawdown, days since last signal), an interactive Plotly price chart
with the moving averages and signal markers (1Y/5Y/10Y/Max buttons, log-scale toggle), and the Bilello-style
table of forward price returns at 30d / 90d / 180d / 1Y / 3Y / 5Y / 10Y (21/63/126/252/756/1260/2520 trading
days) plus max drawdown within 5 years of the signal, with Average, Trimmed Average and % Positive rows.
"Download table as PNG" saves a share-ready image. A dash means that window hasn't finished yet.

Logo: add `assets/logo.png` and it becomes the header logo and the browser-tab favicon automatically.
(Streamlit Community Cloud does not let apps set the iPhone/Android home-screen icon.)

Data: Yahoo Finance via `yfinance` (cached 1 day). Research only, not investment advice. No trading.

## Crash Dip-Buy Study (second mode, top selector)
Rule from the CharlieWu1906 TQQQ post: buy a fixed $ amount ONLY on the first trading day the Close is down X% from
the running all-time-high Close, then require a NEW all-time high before the next buy; hold forever, never sell.
Controls: ticker (any), presets (TQQQ -30%, QQQ -20%, QQQ -30%, SOXL -30%, each $2k), threshold 5-80%, buy amount,
start (inception or custom date), re-arm rule ("New All-Time High (post rule)" or "Every -X% step from last buy").
Outputs: KPI cards (invested, value, multiple, XIRR, buys, max portfolio drawdown + date, drawdown from ATH now,
exact next trigger price), Crash-Only vs Monthly DCA (same total capital), Plotly price/ATH/buy chart and portfolio
vs. cash-invested chart with drawdown pane (log/linear, 1Y-All window), trade log with CSV download, and Bilello-style
forward returns (1M/3M/6M/1Y/3Y/5Y) with Average, Trimmed Mean and % Positive. Price returns on Close, no dividends.
Logic lives in crash_study.py (no Streamlit); python test_crash.py runs unit checks plus live backtests.

## Phone / tablet
Mobile CSS: 44px touch targets, 16px inputs (no iOS zoom), 2-column KPI grid in portrait, compact 4-column KPIs
with the two charts side by side in landscape, safe-area padding, charts never trap vertical scroll
(scrollZoom off, drag off), wide tables scroll sideways. Controls sit in an expander at the top (no sidebar).

## Save as an app icon
- iPhone/iPad (Safari): open the URL, tap Share, "Add to Home Screen", name it Prob Edge, Add. Opens full screen.
- Mac (Chrome/Edge): open the URL, menu > "Cast, save and share" > "Install page as app" (Edge: Apps > Install this site as an app).
- Mac (Safari 17+): File > "Add to Dock".
- Windows (Chrome/Edge): open the URL, click the install icon in the address bar (or menu > "Install Prob Edge").
Streamlit Community Cloud can't set a custom home-screen icon; the icon is the page favicon (assets/logo.png) or a screenshot of the page.

## Tests
python test_crash.py (crash logic) | python test_ma_dca.py (MA vs DCA) | python test_signal_types.py (50/200, price vs 50 SMA, price vs 200 SMA on TSLA and QQQ) | python test_live.py <url> (health + browser)

## Run locally
```bash
pip install -r requirements.txt
streamlit run app.py
```
