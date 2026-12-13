"""Crash Dip-Buy Study logic for Prob Edge (pure pandas/numpy, no Streamlit).

Rule (from the CharlieWu1906 TQQQ post): buy a fixed dollar amount ONLY on the first trading day the Close is
down X% from the running all-time-high Close, then require a NEW all-time high before the next buy. Never sell.
Optional variant "step": during a deep crash also buy every further X% drop from the last buy price; re-arm at a new ATH.
Price returns only (Yahoo Close, split-adjusted, no dividends). Research only.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

RULE_ATH = "ath"
RULE_STEP = "step"
FWD_HORIZONS = [("1M", 21), ("3M", 63), ("6M", 126), ("1Y", 252), ("3Y", 756), ("5Y", 1260)]


def fetch_prices(ticker: str, start: str = "1970-01-01") -> pd.Series:
    """Full available Close history (so the all-time high is the real one). Raises if nothing came back."""
    import yfinance as yf
    df = yf.download(ticker, start=start, progress=False, auto_adjust=False)
    if df is None or df.empty or "Close" not in df.columns.get_level_values(0):
        raise ValueError("no data")
    p = df["Close"].squeeze()
    if isinstance(p, pd.DataFrame):
        p = p.iloc[:, 0]
    p = p.dropna().astype(float)
    if p.empty:
        raise ValueError("no data")
    return p


def xirr(dates, flows) -> float:
    """Annualised money-weighted return. Negative = cash out (buys), positive = ending value. NaN if undefined."""
    d = pd.to_datetime(pd.Series(list(dates)))
    f = np.asarray(flows, dtype=float)
    if len(f) < 2 or not (f < 0).any() or not (f > 0).any():
        return float("nan")
    t = ((d - d.iloc[0]).dt.days.values) / 365.0
    lo, hi = -0.9999, 1000.0
    fn = lambda r: float(np.sum(f / (1.0 + r) ** t))
    flo, fhi = fn(lo), fn(hi)
    if np.sign(flo) == np.sign(fhi):
        return float("nan")
    for _ in range(200):
        mid = (lo + hi) / 2
        fm = fn(mid)
        if np.sign(fm) == np.sign(flo):
            lo, flo = mid, fm
        else:
            hi = mid
    return (lo + hi) / 2


def max_drawdown(value: pd.Series) -> tuple[float, pd.Timestamp | None]:
    """Peak-to-trough drawdown of a value series: (fraction e.g. -0.816, trough date)."""
    v = value[value > 0]
    if v.empty:
        return float("nan"), None
    dd = v / v.cummax() - 1.0
    return float(dd.min()), dd.idxmin()


def run_study(prices: pd.Series, threshold_pct: float, amount: float, start=None, rule: str = RULE_ATH) -> dict:
    """Backtest. The all-time high uses the FULL price history passed in; buys only happen on/after `start`."""
    p = prices.astype(float).dropna()
    thr = float(threshold_pct) / 100.0
    ath = p.cummax()
    idx = p.index
    i0 = 0 if start is None else int(idx.searchsorted(pd.Timestamp(start)))
    if i0 >= len(idx):
        raise ValueError("start after last price")
    armed = bool(p.iloc[i0] / ath.iloc[i0] - 1.0 > -thr)   # starting inside a deeper crash waits for a new ATH
    last_buy = None
    trades = []
    for i in range(i0, len(idx)):
        close = float(p.iloc[i])
        prev_ath = float(ath.iloc[i - 1]) if i > 0 else close
        if close > prev_ath:                        # new all-time high: re-arm
            armed, last_buy = True, None
            continue
        a = float(ath.iloc[i])
        if armed:
            trig = a * (1.0 - thr)
            if close <= trig:
                trades.append((idx[i], "Crash", a, trig, close))
                armed, last_buy = False, close
        elif rule == RULE_STEP and last_buy is not None:
            trig = last_buy * (1.0 - thr)
            if close <= trig:
                trades.append((idx[i], "Step", a, trig, close))
                last_buy = close
    tr = pd.DataFrame(trades, columns=["Date", "Type", "PriorATH", "Trigger", "Price"])
    end_price = float(p.iloc[-1])
    ath_now = float(ath.iloc[-1])
    status = {"armed": armed, "ath": ath_now, "ath_date": p.idxmax(),
              "dd_now": end_price / ath_now - 1.0, "price": end_price, "last_buy": last_buy,
              "trigger": None, "rearm_above": None, "trigger_after_rearm": ath_now * (1.0 - thr)}
    if armed:
        status["trigger"] = ath_now * (1.0 - thr)
    else:
        status["rearm_above"] = ath_now
        if rule == RULE_STEP and last_buy is not None:
            status["trigger"] = last_buy * (1.0 - thr)
    out = {"prices": p, "ath": ath, "dd": p / ath - 1.0, "trades": tr, "status": status, "threshold": thr,
           "amount": float(amount), "rule": rule, "start": idx[i0], "end": idx[-1]}
    if tr.empty:
        out.update(invested=0.0, value=0.0, shares=0.0, portfolio=None)
        return out
    tr = tr.copy()
    tr["Cash"] = float(amount)
    tr["Shares"] = tr["Cash"] / tr["Price"]
    tr["Drawdown"] = (tr["Price"] / tr["PriorATH"] - 1.0) * 100.0
    tr["ValueToday"] = tr["Shares"] * end_price
    tr["Gain"] = (end_price / tr["Price"] - 1.0) * 100.0
    out["trades"] = tr
    first = tr["Date"].iloc[0]
    win = p.loc[first:]
    sh = tr.set_index("Date")["Shares"].groupby(level=0).sum().reindex(win.index).fillna(0).cumsum()
    inv = tr.set_index("Date")["Cash"].groupby(level=0).sum().reindex(win.index).fillna(0).cumsum()
    val = sh * win
    port = pd.DataFrame({"Value": val, "Invested": inv, "Shares": sh})
    port["Drawdown"] = (val / val.cummax() - 1.0) * 100.0
    mdd, mdd_date = max_drawdown(val)
    invested = float(inv.iloc[-1])
    value = float(val.iloc[-1])
    flows = list(-tr["Cash"].values) + [value]
    dts = list(tr["Date"]) + [idx[-1]]
    held_days = (idx[-1] - first).days
    out.update(portfolio=port, invested=invested, value=value, shares=float(sh.iloc[-1]),
               multiple=value / invested, total_return=(value / invested - 1.0) * 100.0,
               xirr=xirr(dts, flows) if held_days >= 365 else float("nan"), held_days=held_days,
               max_dd=mdd * 100.0, max_dd_date=mdd_date, n_buys=len(tr))
    return out


def monthly_dca(prices: pd.Series, total_capital: float, start) -> dict | None:
    """Invest the same total capital in equal parts on the first trading day of every month, start -> last price."""
    p = prices.astype(float).dropna()
    p = p.loc[pd.Timestamp(start):]
    if p.empty or total_capital <= 0:
        return None
    ym = p.index.to_period("M")
    firsts = p.groupby(ym).head(1)
    n = len(firsts)
    each = total_capital / n
    sh = (each / firsts).reindex(p.index).fillna(0).cumsum()
    inv = pd.Series(each, index=firsts.index).reindex(p.index).fillna(0).cumsum()
    val = sh * p
    mdd, mdd_date = max_drawdown(val)
    value = float(val.iloc[-1])
    flows = [-each] * n + [value]
    dts = list(firsts.index) + [p.index[-1]]
    held_days = (p.index[-1] - firsts.index[0]).days
    return {"n": n, "each": each, "invested": float(inv.iloc[-1]), "value": value, "multiple": value / total_capital,
            "total_return": (value / total_capital - 1.0) * 100.0, "max_dd": mdd * 100.0, "max_dd_date": mdd_date,
            "xirr": xirr(dts, flows) if held_days >= 365 else float("nan"),
            "portfolio": pd.DataFrame({"Value": val, "Invested": inv})}


def forward_returns(prices: pd.Series, trades: pd.DataFrame) -> pd.DataFrame:
    """Price return (%) from each buy-date close over trading-day horizons; NaN if that window hasn't finished."""
    p = prices.astype(float).dropna()
    rows = []
    for d in trades["Date"]:
        pos = int(p.index.get_loc(d))
        rec = {"Date": d, "Price": float(p.iloc[pos])}
        for lab, h in FWD_HORIZONS:
            rec[lab] = (float(p.iloc[pos + h]) / rec["Price"] - 1.0) * 100.0 if pos + h < len(p) else np.nan
        rows.append(rec)
    return pd.DataFrame(rows)
