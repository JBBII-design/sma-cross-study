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

# ================================================================ timed exit / window peak
RULE_EXIT = "exit"
EXIT_HOLD_DAYS = {"1M": 21, "3M": 63, "6M": 126, "1Y": 252, "2Y": 504}


def window_slice(prices: pd.Series, years: float | None = None, start=None) -> pd.Series:
    """Prices inside the study window. years = look back N years from the last close; start = explicit first date."""
    p = prices.astype(float).dropna()
    if years is not None:
        s = p.index[-1] - pd.DateOffset(years=years)
        return p.loc[p.index >= s]
    if start is not None:
        return p.loc[p.index >= pd.Timestamp(start)]
    return p


def simulate(prices: pd.Series, threshold_pct: float, amount: float, rule: str = RULE_EXIT,
             hold_days: int | None = None) -> dict:
    """Run the crash-buy rules on the prices given (the study window). The running peak uses ONLY these prices.

    hold_days=None -> hold forever (existing behaviour; rule is RULE_ATH or RULE_STEP).
    hold_days=N    -> every buy is sold at the close N trading days later; proceeds go to cash.
        rule RULE_EXIT ("After exit"): one open position at a time; after a sale the peak resets and is the highest
             close since the exit date; the next buy is the first close X% below that peak.
        rule RULE_ATH: buy on the first X% drop from the running window peak, re-armed by a new window high;
             positions may overlap.
        rule RULE_STEP: like RULE_ATH plus extra buys every further X% drop from the last buy; may overlap.
    A trade whose exit would fall after the last date stays open and is marked to market at the last close.
    """
    p = prices.astype(float).dropna()
    idx = p.index
    n = len(idx)
    thr = float(threshold_pct) / 100.0
    timed = hold_days is not None
    if not timed and rule == RULE_EXIT:
        rule = RULE_ATH
    closes = p.values
    trades: list[dict] = []
    open_pos: list[int] = []
    peak = float(closes[0])
    peak_i = 0
    armed = True
    last_buy = None
    in_mkt = np.zeros(n, dtype=bool)
    equity = np.zeros(n)
    cash = 0.0
    shares_open = 0.0

    def open_trade(i, typ, trig, c):
        nonlocal shares_open
        t = {"buy_i": i, "Type": typ, "peak": peak, "trigger": trig, "price": c,
             "shares": float(amount) / c,
             "exit_i": (i + hold_days) if (timed and i + hold_days < n) else None}
        trades.append(t)
        open_pos.append(len(trades) - 1)
        shares_open += t["shares"]

    for i in range(n):
        c = float(closes[i])
        exited_today = False
        if timed:
            for k in list(open_pos):
                t = trades[k]
                if t["exit_i"] is not None and t["exit_i"] == i:
                    cash += t["shares"] * c
                    shares_open -= t["shares"]
                    t["sell_price"] = c
                    open_pos.remove(k)
                    exited_today = True
        if timed and rule == RULE_EXIT and exited_today:
            peak, peak_i, armed, last_buy = c, i, True, None      # peak resets from the exit date
        elif i > 0 and c > peak:
            peak, peak_i = c, i
            armed, last_buy = True, None
        elif i > 0:
            blocked = timed and rule == RULE_EXIT and bool(open_pos)
            if armed and not blocked:
                trig = peak * (1.0 - thr)
                if c <= trig:
                    open_trade(i, "Crash", trig, c)
                    armed, last_buy = False, c
            elif rule == RULE_STEP and last_buy is not None and not armed:
                trig = last_buy * (1.0 - thr)
                if c <= trig:
                    open_trade(i, "Step", trig, c)
                    last_buy = c
        in_mkt[i] = shares_open > 1e-12
        equity[i] = cash + shares_open * c

    end_price = float(closes[-1])
    rows = []
    for t in trades:
        closed = t.get("sell_price") is not None
        sell_p = t["sell_price"] if closed else end_price
        rows.append({
            "BuyDate": idx[t["buy_i"]], "Type": t["Type"], "Peak": t["peak"], "Trigger": t["trigger"],
            "BuyPrice": t["price"], "SellDate": idx[t["exit_i"]] if closed else pd.NaT,
            "SellPrice": t["sell_price"] if closed else np.nan, "Status": "Closed" if closed else "Open",
            "Shares": t["shares"], "Cash": float(amount), "Value": t["shares"] * sell_p,
            "PnL": t["shares"] * sell_p - float(amount), "Return": (sell_p / t["price"] - 1.0) * 100.0,
            "DaysHeld": (t["exit_i"] if closed else n - 1) - t["buy_i"],
        })
    tr = pd.DataFrame(rows)
    eq = pd.Series(equity, index=idx)
    out = {"prices": p, "trades": tr, "equity": eq, "in_market": pd.Series(in_mkt, index=idx), "rule": rule,
           "timed": timed, "hold_days": hold_days, "threshold": thr, "amount": float(amount),
           "start": idx[0], "end": idx[-1], "cash_end": cash}
    st = {"price": end_price, "peak": peak, "peak_date": idx[peak_i], "armed": armed, "open": bool(open_pos),
          "dd_from_peak": end_price / peak - 1.0, "trigger": None, "rearm_above": None}
    if timed and rule == RULE_EXIT and open_pos:
        t = trades[open_pos[0]]
        planned = t["buy_i"] + hold_days
        st["open_trade"] = {"buy_date": idx[t["buy_i"]], "buy_price": t["price"], "days_left": planned - (n - 1),
                            "planned_exit": None, "ret": (end_price / t["price"] - 1.0) * 100.0}
    elif armed:
        st["trigger"] = peak * (1.0 - thr)
    else:
        if rule == RULE_STEP and last_buy is not None:
            st["trigger"] = last_buy * (1.0 - thr)
        st["rearm_above"] = peak
    out["status"] = st
    if tr.empty:
        out.update(n_trades=0, invested=0.0, value=0.0)
        return out
    rets = tr["Return"]
    invested = float(amount) * len(tr)
    value = float(eq.iloc[-1])
    mdd, mdd_date = max_drawdown(eq[eq > 0]) if (eq > 0).any() else (float("nan"), None)
    yrs = max((idx[-1] - idx[0]).days / 365.25, 1e-9)
    tot = value / invested
    cagr = (tot ** (1.0 / yrs) - 1.0) * 100.0 if tot > 0 and yrs >= 1.0 else float("nan")
    flows, dts = [], []
    for _, t in tr.iterrows():
        flows.append(-float(amount)); dts.append(t["BuyDate"])
        if t["Status"] == "Closed":
            flows.append(float(t["Value"])); dts.append(t["SellDate"])
    open_val = float(tr.loc[tr["Status"] == "Open", "Value"].sum())
    if open_val > 0:
        flows.append(open_val); dts.append(idx[-1])
    xi = xirr(dts, flows) if (idx[-1] - tr["BuyDate"].iloc[0]).days >= 365 else float("nan")
    out.update(n_trades=len(tr), n_closed=int((tr["Status"] == "Closed").sum()),
               n_open=int((tr["Status"] == "Open").sum()), invested=invested, value=value, pnl=value - invested,
               total_return=(tot - 1.0) * 100.0, win_rate=float((rets > 0).mean() * 100.0),
               avg_ret=float(rets.mean()), med_ret=float(rets.median()), cagr=cagr, years=yrs,
               xirr=xi * 100.0 if not pd.isna(xi) else float("nan"),
               max_dd=mdd * 100.0 if not pd.isna(mdd) else float("nan"), max_dd_date=mdd_date,
               time_in_mkt=float(in_mkt.mean() * 100.0))
    return out


def buy_and_hold(prices: pd.Series, capital: float) -> dict:
    """Invest `capital` at the first close of the window and hold to the last close."""
    p = prices.astype(float).dropna()
    val = capital * p / float(p.iloc[0])
    mdd, mdd_date = max_drawdown(val)
    yrs = max((p.index[-1] - p.index[0]).days / 365.25, 1e-9)
    tot = float(val.iloc[-1]) / capital
    return {"invested": capital, "value": float(val.iloc[-1]), "pnl": float(val.iloc[-1]) - capital,
            "total_return": (tot - 1.0) * 100.0,
            "cagr": ((tot ** (1 / yrs) - 1) * 100.0) if yrs >= 1 else float("nan"),
            "max_dd": mdd * 100.0, "max_dd_date": mdd_date, "series": val}


def ma_cross_strategy(prices: pd.Series, bull: pd.Series, bear: pd.Series, capital: float) -> dict:
    """Long/cash MA-cross strategy on the window `prices`.

    bull/bear are boolean Series (same index as the FULL price history) marking bullish/bearish crosses, computed with
    the moving averages from the full history. Trades execute at the close of the cross day.
    Start: if the bullish side is already in force at the window start (last cross before it was bullish), the strategy
    starts invested; otherwise it starts in cash. Cash earns nothing. Returns a dict shaped like simulate() output so the
    same comparison table and equity chart can be reused.
    """
    p = prices.astype(float).dropna()
    idx = p.index
    n = len(idx)
    b = bull.reindex(idx).fillna(False).astype(bool).values
    s = bear.reindex(idx).fillna(False).astype(bool).values
    # state before the window: last cross strictly before idx[0]
    before_b = bull[bull.index < idx[0]]
    before_s = bear[bear.index < idx[0]]
    last_b = before_b[before_b].index.max() if before_b.any() else None
    last_s = before_s[before_s].index.max() if before_s.any() else None
    invested_state = last_b is not None and (last_s is None or last_b > last_s)
    cash = 0.0 if invested_state else float(capital)
    shares = float(capital) / float(p.iloc[0]) if invested_state else 0.0
    equity = np.zeros(n)
    in_mkt = np.zeros(n, dtype=bool)
    trades = []
    entry = {"date": idx[0], "price": float(p.iloc[0]), "i": 0} if invested_state else None
    for i in range(n):
        c = float(p.iloc[i])
        # a cross on the first day of the window is acted on at that close
        if b[i] and shares == 0.0:
            shares = cash / c
            cash = 0.0
            entry = {"date": idx[i], "price": c, "i": i}
        elif s[i] and shares > 0.0:
            cash = shares * c
            trades.append((entry, idx[i], c, "Closed"))
            shares = 0.0
            entry = None
        equity[i] = cash + shares * c
        in_mkt[i] = shares > 0
    if shares > 0.0 and entry is not None:
        trades.append((entry, pd.NaT, np.nan, "Open"))
    rows = []
    for e, sd, sp, status in trades:
        exit_p = sp if status == "Closed" else float(p.iloc[-1])
        rows.append({"BuyDate": e["date"], "BuyPrice": e["price"], "SellDate": sd, "SellPrice": sp, "Status": status,
                     "Return": (exit_p / e["price"] - 1.0) * 100.0})
    tr = pd.DataFrame(rows, columns=["BuyDate", "BuyPrice", "SellDate", "SellPrice", "Status", "Return"])
    eq = pd.Series(equity, index=idx)
    value = float(eq.iloc[-1])
    mdd, mdd_date = max_drawdown(eq[eq > 0])
    yrs = max((idx[-1] - idx[0]).days / 365.25, 1e-9)
    tot = value / float(capital)
    rets = tr["Return"] if len(tr) else pd.Series(dtype=float)
    return {"prices": p, "equity": eq, "trades": tr, "timed": False, "rule": RULE_ATH,
            "start": idx[0], "end": idx[-1], "started_invested": invested_state,
            "invested": float(capital), "value": value, "pnl": value - float(capital),
            "total_return": (tot - 1.0) * 100.0,
            "cagr": ((tot ** (1.0 / yrs) - 1.0) * 100.0) if tot > 0 and yrs >= 1 else float("nan"),
            "max_dd": mdd * 100.0, "max_dd_date": mdd_date, "time_in_mkt": float(in_mkt.mean() * 100.0),
            "n_trades": len(tr), "n_closed": int((tr["Status"] == "Closed").sum()) if len(tr) else 0,
            "n_open": int((tr["Status"] == "Open").sum()) if len(tr) else 0,
            "win_rate": float((rets > 0).mean() * 100.0) if len(rets) else float("nan"),
            "in_market_now": bool(in_mkt[-1])}


def cross_flags(prices: pd.Series, fast: pd.Series | None, slow: pd.Series, kind: str):
    """(bull, bear) boolean Series using the same rule as the MA Cross Study."""
    upper = prices if kind == "price" else fast
    valid = upper.notna() & slow.notna() & upper.shift(1).notna() & slow.shift(1).notna()
    bull = valid & (upper > slow) & (upper.shift(1) <= slow.shift(1))
    bear = valid & (upper < slow) & (upper.shift(1) >= slow.shift(1))
    return bull, bear
