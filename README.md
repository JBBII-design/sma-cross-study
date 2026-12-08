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

## Deploy on Streamlit Community Cloud

1. Put these files in a public GitHub repo.
2. At https://share.streamlit.io, choose **Create app**, pick the repo, branch `main`, main file `app.py`.
3. Under **Advanced settings**, choose **Python 3.12** (numpy 2.5.x needs Python 3.12 or newer).
4. Click **Deploy**.

Free Community Cloud apps go to sleep after a while without visitors. Opening the
link again shows a wake-up screen; tap the button to wake it (it takes a little while).
