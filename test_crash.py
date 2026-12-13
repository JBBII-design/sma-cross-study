#!/usr/bin/env python3
"""Backtest + unit checks for crash_study.py (the same functions the app uses).
Run:  python test_crash.py            (synthetic checks + live Yahoo numbers)
"""
import sys
import numpy as np
import pandas as pd
import crash_study as cs


def synthetic_checks():
    idx = pd.bdate_range("2020-01-01", periods=12)
    # ATH 100, crash to 69 (-31% => buy), 60 (no buy), back to 99 (no new ATH, no re-arm), 100 (== ATH, not new),
    # 101 new ATH (re-arm), 70 (-30.7% buy again)
    px = pd.Series([100, 90, 69, 60, 80, 99, 100, 101, 95, 70, 65, 40], index=idx, dtype=float)
    r = cs.run_study(px, 30, 2000)
    t = r["trades"]
    assert list(t["Price"]) == [69.0, 70.0], list(t["Price"])
    assert abs(t["Shares"].iloc[0] - 2000 / 69) < 1e-9 and r["invested"] == 4000
    # step variant: after the buy at 69 also buy at <= 48.3 (40 at the end), and after buy at 70 trigger = 49 -> 40
    s = cs.run_study(px, 30, 2000, rule=cs.RULE_STEP)
    assert list(s["trades"]["Price"]) == [69.0, 70.0, 40.0], list(s["trades"]["Price"])
    assert list(s["trades"]["Type"]) == ["Crash", "Crash", "Step"]
    # a day that is exactly -30.0% triggers (<=)
    px2 = pd.Series([100, 70.0, 80], index=idx[:3])
    assert len(cs.run_study(px2, 30, 1000)["trades"]) == 1
    # no repeat buys without a new ATH
    px3 = pd.Series([100, 60, 50, 40, 99, 50], index=idx[:6])
    assert len(cs.run_study(px3, 30, 1000)["trades"]) == 1
    # status
    st = r["status"]
    assert st["armed"] is False and st["rearm_above"] == 101.0
    assert abs(cs.xirr([pd.Timestamp("2020-01-01"), pd.Timestamp("2021-01-01")], [-100, 110]) - 0.10) < 0.01
    print("synthetic checks OK")


def fmt(r, label, dca):
    s = r["status"]
    print(f"\n=== {label} ===")
    print(f"data {r['prices'].index[0].date()} -> {r['end'].date()}   study start {r['start'].date()}")
    if r["trades"].empty:
        print("no buys"); return
    print(f"buys {r['n_buys']}  invested ${r['invested']:,.0f}  value ${r['value']:,.0f}  multiple {r['multiple']:.2f}x  "
          f"return {r['total_return']:+,.1f}%  XIRR {r['xirr']*100:.1f}%")
    print(f"max portfolio DD {r['max_dd']:.1f}% on {r['max_dd_date'].date()}")
    print(f"current DD from ATH {s['dd_now']*100:.1f}%  (price ${s['price']:.2f}, ATH ${s['ath']:.2f} on {s['ath_date'].date()})")
    print(f"armed={s['armed']}  next trigger={'$%.2f' % s['trigger'] if s['trigger'] else 'n/a'}  re-arm above={'$%.2f' % s['rearm_above'] if s['rearm_above'] else '-'}  "
          f"trigger after re-arm at current ATH=${s['trigger_after_rearm']:.2f}")
    if dca:
        print(f"Monthly DCA same ${dca['invested']:,.0f} over {dca['n']} months (${dca['each']:,.2f}/mo): value ${dca['value']:,.0f}  "
              f"{dca['multiple']:.2f}x  maxDD {dca['max_dd']:.1f}% on {dca['max_dd_date'].date()}  XIRR {dca['xirr']*100:.1f}%")
    print(r["trades"][["Date", "Type", "PriorATH", "Trigger", "Price", "Drawdown", "ValueToday", "Gain"]]
          .assign(Date=lambda d: d["Date"].dt.date).round(2).to_string(index=False))


if __name__ == "__main__":
    synthetic_checks()
    cache = {}
    def px(t):
        if t not in cache:
            cache[t] = cs.fetch_prices(t)
        return cache[t]
    cases = [("TQQQ -30% $2k inception", "TQQQ", 30, None), ("QQQ -20% $2k inception", "QQQ", 20, None),
             ("QQQ -30% $2k inception", "QQQ", 30, None), ("QQQ -20% $2k from 2000-01-01", "QQQ", 20, "2000-01-01"),
             ("QQQ -30% $2k from 2000-01-01", "QQQ", 30, "2000-01-01")]
    for label, t, thr, start in cases:
        p = px(t)
        r = cs.run_study(p, thr, 2000, start=start)
        d = cs.monthly_dca(p, r["invested"], r["start"]) if r["invested"] else None
        fmt(r, label, d)
