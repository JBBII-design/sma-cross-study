"""Crossover accuracy for the three MA Cross Study signals.

Signals covered:
  - 50/200 SMA crossover
  - Price crossing the 50-day SMA
  - Price crossing the 200-day SMA

Each signal is checked in all three directions (above / below / both) on TSLA and QQQ,
including forward returns, trimmed averages, max drawdown, the price chart, the table
PNG, and the MA Cross vs monthly DCA backtest. Synthetic series cover equality touches,
gap crosses, and a trend with no cross.

Usage: python test_signal_types.py
"""
import logging

logging.getLogger("streamlit").setLevel(logging.ERROR)

import numpy as np
import pandas as pd
import yfinance as yf

import crash_study as cs
import crash_timed_ui as ctu
import app

STUDY = ["50/200 SMA", "Price crossing 50-day SMA", "Price crossing 200-day SMA"]
TICKERS = ["TSLA", "QQQ"]


def load(ticker: str) -> pd.Series:
    df = yf.download(ticker, start="2000-01-01", progress=False, auto_adjust=False)
    if df is None or df.empty:
        raise RuntimeError(f"no prices for {ticker}")
    prices = df["Close"].squeeze()
    if isinstance(prices, pd.DataFrame):
        prices = prices.iloc[:, 0]
    prices = prices.dropna()
    if prices.empty:
        raise RuntimeError(f"no prices for {ticker}")
    return prices


def manual_flags(upper: pd.Series, lower: pd.Series):
    """Independent copy of the cross rule: strict cross, previous bar on the other side or equal."""
    prev_u, prev_l = upper.shift(1), lower.shift(1)
    valid = upper.notna() & lower.notna() & prev_u.notna() & prev_l.notna()
    above = valid & (upper > lower) & (prev_u <= prev_l)
    below = valid & (upper < lower) & (prev_u >= prev_l)
    return above, below


def upper_lower(prices: pd.Series, signal: str):
    cfg = app.SIGNALS[signal]
    fast, slow = app.signal_lines(prices, signal)
    upper = prices if cfg["kind"] == "price" else fast
    return cfg, fast, slow, upper


def assert_flags_match_rows(prices, upper, lower, flagged: pd.Series, strict_gt: bool):
    """Every flagged day is a cross of the previous row, and no other row qualifies."""
    hits = []
    for i in range(1, len(prices)):
        u, l = upper.iloc[i], lower.iloc[i]
        pu, pl = upper.iloc[i - 1], lower.iloc[i - 1]
        if pd.isna(u) or pd.isna(l) or pd.isna(pu) or pd.isna(pl):
            assert not bool(flagged.iloc[i])
            continue
        if strict_gt:
            is_cross = (u > l) and (pu <= pl)
        else:
            is_cross = (u < l) and (pu >= pl)
        assert bool(flagged.iloc[i]) == bool(is_cross)
        if is_cross:
            hits.append(prices.index[i])
    assert list(flagged.index[flagged]) == hits


def check_returns(prices: pd.Series, res: pd.DataFrame):
    assert list(res["Date"]) == sorted(res["Date"], reverse=True)
    done = res[res["1Y"].notna()]
    assert len(done) >= 1, "expected at least one completed 1Y window"
    row = done.iloc[len(done) // 2]
    future = prices.loc[prices.index >= row["Date"]]
    start = float(future.iloc[0])
    for lab, h in app.HORIZONS:
        if len(future) > h:
            expected = (float(future.iloc[h]) / start - 1) * 100
            assert abs(float(row[lab]) - expected) < 1e-6, (lab, row[lab], expected)
        else:
            assert pd.isna(row[lab])
    path = future.iloc[1:app.DD_WINDOW + 1].astype(float)
    peak = np.maximum(start, path.cummax())
    expected_dd = float(((path / peak - 1) * 100).min())
    assert abs(float(row[app.DD_LABEL]) - expected_dd) < 1e-6
    assert (res[app.DD_LABEL].dropna() <= 0).all()
    summary = dict(app.summarize(res, True))
    assert set(summary) == {"Average", "Trimmed Avg", "% Positive"}
    y = res["1Y"].dropna().sort_values()
    if len(y) >= 3:
        assert abs(summary["Trimmed Avg"]["1Y"] - float(y.iloc[1:-1].mean())) < 1e-6
    pos = summary["% Positive"]["1Y"]
    assert 0 <= pos <= 100


def check_render(prices: pd.Series, signal: str, ticker: str, res: pd.DataFrame):
    cfg = app.SIGNALS[signal]
    title = f"{ticker} {signal}"
    stats = app.stats_html(res.head(30).reset_index(drop=True), signal, ticker, prices.index[-1])
    assert signal in stats and ticker in stats
    shown = res.head(15).reset_index(drop=True)
    fig = app.build_chart(prices, shown, signal, ticker, False)
    names = [tr.name for tr in fig.data]
    slow_name = app.LEGEND_NAMES.get(cfg["slow_name"], cfg["slow_name"])
    assert slow_name in names and "Price" in names
    if cfg["kind"] == "price":
        assert cfg["fast_name"] is None
        other = "200-day SMA" if "50-day" in signal else "50-day SMA"
        assert other not in names
    else:
        assert "50-day SMA" in names and "200-day SMA" in names
    present = {t for t in shown["Type"].unique()}
    for label in present:
        assert any(label in (n or "") for n in names)
    assert fig.to_plotly_json()["data"]
    header, body, summary = app.build_model(shown, True)
    html = app.build_html(header, body, summary, title, "foot")
    assert "Trimmed Avg" in html and "% Positive" in html
    for label in present:
        assert label in html
    png = app.render_png(shown, True, title, "foot | a | b | c")
    assert png.startswith(b"\x89PNG\r\n\x1a\n") and len(png) > 1000


def check_dca(prices: pd.Series, signal: str, ticker: str):
    cfg = app.SIGNALS[signal]
    fast, slow = app.signal_lines(prices, signal)
    bull, bear = cs.cross_flags(prices, fast, slow, cfg["kind"])
    result = cs.ma_cross_strategy(prices, bull, bear, 10_000)
    bh = cs.buy_and_hold(prices, 10_000)
    dca = cs.monthly_dca(prices, 10_000, prices.index[0])
    assert result["n_trades"] >= 1
    assert result["equity"].index.equals(prices.index)
    assert abs(result["equity"].iloc[-1] - result["value"]) < 1e-4
    trades = result["trades"]
    for d in trades["BuyDate"]:
        if d != prices.index[0]:
            assert bool(bull.loc[d]), (ticker, signal, d)
    for d in trades.loc[trades["Status"] == "Closed", "SellDate"]:
        assert bool(bear.loc[d]), (ticker, signal, d)
    html = ctu.compare_html(result, bh, dca)
    assert "Monthly DCA" in html and "Buy &amp; hold" in html
    assert ctu.price_chart(result, ticker, False).to_plotly_json()["data"]
    assert "Strategy equity" in [tr.name for tr in ctu.equity_chart(result, bh, dca, True).data]
    return result


def check_ticker(ticker: str, prices: pd.Series):
    counts = {}
    print(f"\n{ticker}  {prices.index[0]:%m/%d/%Y} → {prices.index[-1]:%m/%d/%Y}  {len(prices)} closes")
    for signal in STUDY:
        cfg, fast, slow, upper = upper_lower(prices, signal)
        if signal == "50/200 SMA":
            pd.testing.assert_series_equal(fast, prices.rolling(50).mean())
            pd.testing.assert_series_equal(slow, prices.rolling(200).mean())
        elif signal == "Price crossing 50-day SMA":
            assert fast is None
            pd.testing.assert_series_equal(slow, prices.rolling(50).mean())
        else:
            assert fast is None
            pd.testing.assert_series_equal(slow, prices.rolling(200).mean())
        bull, bear = cs.cross_flags(prices, fast, slow, cfg["kind"])
        manual_up, manual_dn = manual_flags(upper, slow)
        pd.testing.assert_series_equal(bull, manual_up)
        pd.testing.assert_series_equal(bear, manual_dn)
        assert not (bull & bear).any()
        assert_flags_match_rows(prices, upper, slow, bull, True)
        assert_flags_match_rows(prices, upper, slow, bear, False)
        warmup = max(cfg["slow"][1], cfg["fast"][1] if cfg["fast"] else 0)
        both = app.compute_events(prices, "both", None, signal)
        above = app.compute_events(prices, "golden", None, signal)
        below = app.compute_events(prices, "death", None, signal)
        assert not both.empty and not above.empty and not below.empty
        assert (both["Date"] >= prices.index[warmup]).all()
        assert set(above["Type"]) == {cfg["bull"]}
        assert set(below["Type"]) == {cfg["bear"]}
        assert set(both["Type"]) == {cfg["bull"], cfg["bear"]}
        assert set(above["Date"]).isdisjoint(set(below["Date"]))
        assert set(above["Date"]) | set(below["Date"]) == set(both["Date"])
        assert len(above) + len(below) == len(both)
        # A cross on the final bar has no forward path, so the table omits it and nothing else.
        def kept(flags: pd.Series) -> list:
            return [d for d in flags.index[flags][::-1] if d != prices.index[-1]]
        assert list(above["Date"]) == kept(bull)
        assert list(below["Date"]) == kept(bear)
        assert list(both["Date"]) == sorted(set(kept(bull)) | set(kept(bear)), reverse=True)
        recent = app.compute_events(prices, "both", 10, signal)
        assert len(recent) == 10
        assert list(recent["Date"]) == list(both["Date"].head(10))
        above5 = app.compute_events(prices, "golden", 5, signal)
        assert len(above5) == 5 and set(above5["Type"]) == {cfg["bull"]}
        assert list(above5["Date"]) == list(above["Date"].head(5))
        check_returns(prices, both)
        check_render(prices, signal, ticker, both)
        dca = check_dca(prices, signal, ticker)
        counts[signal] = {
            "above": len(above), "below": len(below), "both": len(both),
            "trades": dca["n_trades"], "in_mkt": dca["time_in_mkt"], "value": dca["value"],
        }
        print(f"  {signal}: above {len(above)}  below {len(below)}  both {len(both)}  "
              f"DCA trades {dca['n_trades']}  in mkt {dca['time_in_mkt']:.0f}%  "
              f"value ${dca['value']:,.0f}")
    n50 = counts["Price crossing 50-day SMA"]["both"]
    n200 = counts["Price crossing 200-day SMA"]["both"]
    nma = counts["50/200 SMA"]["both"]
    assert n50 > n200, (n50, n200)
    assert n50 > nma, (n50, nma)
    return counts


def check_labels():
    assert app.SIGNAL_OPTIONS[:3] == STUDY
    assert app.direction_labels("50/200 SMA") == {
        "both": "Both",
        "above": "Above — 50-day SMA crosses above the 200-day SMA (golden)",
        "below": "Below — 50-day SMA crosses below the 200-day SMA (death)",
    }
    assert app.direction_labels("Price crossing 50-day SMA") == {
        "both": "Both",
        "above": "Above — price crosses above the 50-day SMA",
        "below": "Below — price crosses below the 50-day SMA",
    }
    assert app.direction_labels("Price crossing 200-day SMA")["below"] == (
        "Below — price crosses below the 200-day SMA")
    assert app.DIRECTION_TO_CROSS == {"both": "both", "above": "golden", "below": "death"}


def check_synthetic():
    idx = pd.bdate_range("2020-01-01", periods=8)
    upper = pd.Series([10, 10, 10, 9, 10, 11, 10, 9], index=idx, dtype=float)
    lower = pd.Series([10] * 8, index=idx, dtype=float)
    bull, bear = cs.cross_flags(upper, None, lower, "price")
    # Touching the line is not a cross. Leaving equality to one side is.
    assert list(bull.index[bull]) == [idx[5]]
    assert list(bear.index[bear]) == [idx[3], idx[7]]
    # Gap through the line on one bar.
    gap_u = pd.Series([1, 1, 5], index=idx[:3], dtype=float)
    gap_l = pd.Series([3, 3, 3], index=idx[:3], dtype=float)
    g_bull, g_bear = cs.cross_flags(gap_u, None, gap_l, "price")
    assert list(g_bull.index[g_bull]) == [idx[2]] and not g_bear.any()
    # Smooth uptrend: the study still returns a frame and does not invent a death cross.
    trend_idx = pd.bdate_range("2018-01-01", periods=400)
    trend = pd.Series(np.linspace(100, 180, len(trend_idx)), index=trend_idx)
    for signal in STUDY:
        res = app.compute_events(trend, "death", None, signal)
        assert "Type" not in res.columns or res.empty or set(res["Type"]) <= {app.SIGNALS[signal]["bear"]}
        both = app.compute_events(trend, "both", None, signal)
        assert isinstance(both, pd.DataFrame)


def main():
    check_labels()
    check_synthetic()
    print("labels and synthetic edges OK")
    all_counts = {}
    for ticker in TICKERS:
        all_counts[ticker] = check_ticker(ticker, load(ticker))
    print("\nALL CHECKS PASSED")
    return all_counts


if __name__ == "__main__":
    main()
