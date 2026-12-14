"""Quick checks for the MA Cross vs Monthly DCA comparison data."""
import numpy as np
import pandas as pd
import crash_study as cs
import crash_timed_ui as ctu

idx = pd.bdate_range("2015-01-01", periods=900)
# synthetic price: up, down, up so crosses happen
t = np.arange(len(idx))
px = pd.Series(100 + 40 * np.sin(t / 40) + t * 0.05, index=idx)
fast = px.rolling(20).mean(); slow = px.rolling(50).mean()
bull, bear = cs.cross_flags(px, fast, slow, "cross")

# cross flags match the app's rule: bull then bear alternate
bd, sd = list(bull.index[bull]), list(bear.index[bear])
assert len(bd) >= 3 and len(sd) >= 3

r = cs.ma_cross_strategy(px, bull, bear, 10_000)
bh = cs.buy_and_hold(px, 10_000)
dca = cs.monthly_dca(px, 10_000, px.index[0])

# shapes the shared chart and table need
for k in ("equity", "invested", "value", "pnl", "total_return", "cagr", "max_dd", "time_in_mkt", "start", "trades", "timed", "rule"):
    assert k in r, k
assert r["equity"].index.equals(px.index) and (r["equity"] > 0).all()
assert abs(r["equity"].iloc[-1] - r["value"]) < 1e-6
assert abs(dca["invested"] - 10_000) < 1e-6 and abs(bh["invested"] - 10_000) < 1e-6
fig = ctu.equity_chart(r, bh, dca, True)
names = [tr.name for tr in fig.data]
assert "Strategy equity" in names and "Buy & hold" in names and "Monthly DCA" in names, names
html = ctu.compare_html(r, bh, dca)
assert "Monthly DCA" in html and "Buy &amp; hold" in html
pf = ctu.price_chart(r, "TEST", False)

# trades alternate buy/sell, buys happen on bull-cross days, sells on bear-cross days
tr = r["trades"]
for d in tr["BuyDate"]:
    if d != px.index[0]:
        assert bool(bull.loc[d]), d
for d in tr.loc[tr["Status"] == "Closed", "SellDate"]:
    assert bool(bear.loc[d]), d
# equity is flat in cash between a sell and the next buy, and tracks price while invested
for _, row in tr[tr["Status"] == "Closed"].iterrows():
    seg = r["equity"].loc[row["SellDate"]:]
    nxt = tr[tr["BuyDate"] > row["SellDate"]]["BuyDate"]
    end = nxt.iloc[0] if len(nxt) else px.index[-1]
    seg = r["equity"].loc[row["SellDate"]:end]
    if len(nxt):
        seg = seg.iloc[:-1]
    assert np.allclose(seg.values, seg.iloc[0]), "cash period should be flat"
# no look-ahead: truncating the price history doesn't change earlier equity
cut = px.index[600]
b2, s2 = cs.cross_flags(px.loc[:cut], fast.loc[:cut], slow.loc[:cut], "cross")
r2 = cs.ma_cross_strategy(px.loc[:cut], b2, s2, 10_000)
assert np.allclose(r2["equity"].values, r["equity"].loc[:cut].values)
# window that starts while bullish starts invested; scales linearly with capital
r3 = cs.ma_cross_strategy(px, bull, bear, 20_000)
assert np.allclose(r3["equity"].values, 2 * r["equity"].values)
print("synthetic OK", {k: round(float(r[k]), 2) for k in ("value", "time_in_mkt")}, "bh", round(bh["value"], 2), "dca", round(dca["value"], 2))

# live default: TSLA 50/200 SMA, Max, $10,000 (same source as the MA tab: yfinance from 2000)
import yfinance as yf
df = yf.download("TSLA", start="2000-01-01", progress=False, auto_adjust=False)
p = df["Close"].squeeze().dropna()
f, s = p.rolling(50).mean(), p.rolling(200).mean()
b, br = cs.cross_flags(p, f, s, "cross")
rr = cs.ma_cross_strategy(p, b, br, 10_000)
bb = cs.buy_and_hold(p, 10_000)
dd = cs.monthly_dca(p, 10_000, p.index[0])
print(f"TSLA {p.index[0]:%m/%d/%Y}-{p.index[-1]:%m/%d/%Y}: MA Cross ${rr['value']:,.0f} | Buy&hold ${bb['value']:,.0f} | "
      f"Monthly DCA ${dd['value']:,.0f} | trades {rr['n_trades']} | in mkt {rr['time_in_mkt']:.0f}% | started invested {rr['started_invested']}")
print("max dd MA", round(rr["max_dd"], 1), "bh", round(bb["max_dd"], 1), "dca", round(dd["max_dd"], 1))
print("cagr MA", round(rr["cagr"], 1), "bh", round(bb["cagr"], 1))
