"""Timed-exit / window-peak results for the Crash Dip-Buy Study (UI helpers used by app.py)."""
import html

import numpy as np
import pandas as pd
import plotly.graph_objects as go
from plotly.subplots import make_subplots

import crash_study as cs

NAVY, BLUE, INK, MUTED, GRID, ALT_BG, WHITE = "#12365a", "#1f5fa8", "#1b2733", "#6b7a8a", "#d5dde6", "#f3f6fa", "#ffffff"
GREEN_BG, GREEN_TX, RED_BG, RED_TX, AVG_BG = "#cdeedb", "#14663a", "#f8d3d3", "#a02323", "#e4ecf5"


def usd(v, d=0):
    if v is None or pd.isna(v):
        return "–"
    return f"${v:,.{d}f}"


def px(v):
    return "–" if v is None or pd.isna(v) else (f"${v:,.2f}" if abs(v) >= 1 else f"${v:,.4f}")


def pc(v, signed=True):
    if v is None or pd.isna(v):
        return "–"
    return f"{v:+,.1f}%" if signed else f"{v:,.1f}%"


def tile(k, v, sub="", cls=""):
    return (f'<div class="pe-tile"><div class="k">{html.escape(k)}</div><div class="v {cls}">{html.escape(v)}</div>'
            + (f'<div class="s">{sub}</div>' if sub else "") + "</div>")


def cls_of(v):
    return "" if v is None or pd.isna(v) else ("pos" if v > 0 else ("neg" if v < 0 else ""))


def planned_exit_date(prices_index_len_after: int, last_date: pd.Timestamp, days_left: int) -> str:
    """Approximate calendar date of a future exit (trading days -> business days)."""
    try:
        return (last_date + pd.tseries.offsets.BDay(int(days_left))).strftime("%m/%d/%Y")
    except Exception:
        return "?"


def live_status_text(r: dict, thr_pct: int) -> tuple[str, str]:
    """(headline, detail) for the live status tile."""
    s = r["status"]
    if s.get("open_trade"):
        o = s["open_trade"]
        return (f"Holding since {o['buy_date']:%m/%d/%Y}",
                f"bought at {px(o['buy_price'])}, now {pc(o['ret'])} · exit in {o['days_left']} trading days "
                f"(~{planned_exit_date(0, r['end'], o['days_left'])})")
    if s["armed"] and s["trigger"] is not None:
        return px(s["trigger"]), f'<span class="cd-flag on">ARMED</span> buys at a close ≤ this (−{thr_pct}% from peak {px(s["peak"])})'
    if s["trigger"] is not None:
        return px(s["trigger"]), f'<span class="cd-flag off">STEP</span> or new high > {px(s["rearm_above"])}'
    return (f"New high > {px(s['rearm_above'])}",
            f'<span class="cd-flag off">WAITING</span> then −{thr_pct}% from it')


def kpi_html(r: dict, ticker: str, label: str) -> str:
    thr = int(round(r["threshold"] * 100))
    head, det = live_status_text(r, thr)
    tiles = [
        tile("Trades", f'{r["n_trades"]}', f'{r["n_closed"]} closed · {r["n_open"]} open'),
        tile("Win rate", f'{r["win_rate"]:.0f}%', "trades with return > 0"),
        tile("Avg return / trade", pc(r["avg_ret"]), f'median {pc(r["med_ret"])}', cls_of(r["avg_ret"])),
        tile("Total P&L", usd(r["pnl"]), f'{usd(r["invested"])} deployed · ends {usd(r["value"])}', cls_of(r["pnl"])),
        tile("CAGR on capital deployed", pc(r["cagr"]), f'total {pc(r["total_return"])} over {r["years"]:.1f} yrs', cls_of(r["cagr"])),
        tile("XIRR (money-weighted)", pc(r["xirr"]), "accounts for cash sitting idle", cls_of(r["xirr"])),
        tile("Max drawdown", pc(r["max_dd"]), f'of account equity' + (f' · {r["max_dd_date"]:%m/%d/%Y}' if r["max_dd_date"] is not None else ""), "neg"),
        tile("Time in market", f'{r["time_in_mkt"]:.0f}%', "trading days holding shares"),
        tile("Live status", head, det),
        tile("Now vs window peak", pc(r["status"]["dd_from_peak"] * 100), f'peak {px(r["status"]["peak"])} · {r["status"]["peak_date"]:%m/%d/%Y}',
             "neg" if r["status"]["dd_from_peak"] < -0.0005 else ""),
    ]
    # 10 tiles -> keep even; drop nothing
    return (f'<div class="pe-stats"><div class="hd"><b>Timed exit · KPIs</b><span>{html.escape(ticker)} · {html.escape(label)}</span></div>'
            f'<div class="cd-grid">{ "".join(tiles)}</div></div>')


def compare_html(r: dict, bh: dict, dca: dict | None, note: str | None = None) -> str:
    def row(lab, *vals, best=None):
        tds = ""
        for i, v in enumerate(vals):
            tds += f'<td class="win">{v}</td>' if best == i else f"<td>{v}</td>"
        return f"<tr><td>{lab}</td>{tds}</tr>"

    def best_high(*xs):
        vals = [(-1e18 if x is None or pd.isna(x) else x) for x in xs]
        return int(np.argmax(vals))

    d = dca or {}
    rows = [
        row("Capital deployed", usd(r["invested"]), usd(bh["invested"]), usd(d.get("invested"))),
        row("Ending value", usd(r["value"]), usd(bh["value"]), usd(d.get("value")),
            best=best_high(r["value"], bh["value"], d.get("value"))),
        row("Total P&L", usd(r["pnl"]), usd(bh["pnl"]), usd(d["value"] - d["invested"]) if d else "–",
            best=best_high(r["pnl"], bh["pnl"], (d["value"] - d["invested"]) if d else None)),
        row("Total return", pc(r["total_return"]), pc(bh["total_return"]), pc(d.get("total_return"))),
        row("CAGR", pc(r["cagr"]), pc(bh["cagr"]), "–"),
        row("Max drawdown", pc(r["max_dd"]), pc(bh["max_dd"]), pc(d.get("max_dd")),
            best=best_high(r["max_dd"], bh["max_dd"], d.get("max_dd"))),
        row("Time in market", f'{r["time_in_mkt"]:.0f}%', "100%", "100%"),
    ]
    default_note = (f'Buy-and-hold puts the same {usd(r["invested"])} in at the window start ({r["start"]:%m/%d/%Y}). '
            f'Monthly DCA spreads it evenly over the months of the window. Strategy CAGR is on the summed buy amounts '
            f'over the window length; XIRR reflects when money was actually invested.')
    shown = note if note else default_note
    return (f'<div class="pe-stats"><div class="hd"><b>Strategy vs. Buy-and-Hold vs. Monthly DCA</b><span>same total capital</span></div>'
            f'<div class="pe-scroll"><table class="cd-cmp"><thead><tr><th></th><th>Strategy</th><th>Buy & hold</th><th>Monthly DCA</th></tr></thead>'
            f'<tbody>{"".join(rows)}</tbody></table></div>'
            f'<div style="padding:9px 12px;font-size:12.5px;color:{INK};line-height:1.4;">{shown}</div></div>')


def price_chart(r: dict, ticker: str, log: bool) -> go.Figure:
    p = r["prices"]
    peak = p.cummax() if not (r["timed"] and r["rule"] == cs.RULE_EXIT) else None
    fig = go.Figure()
    fig.add_trace(go.Scatter(x=p.index, y=p.values, name="Price", mode="lines", line=dict(color="#334155", width=1.4),
                             hovertemplate="%{x|%m/%d/%Y}<br>$%{y:,.2f}<extra>Price</extra>"))
    if peak is not None:
        fig.add_trace(go.Scatter(x=peak.index, y=peak.values, name="Window peak", mode="lines",
                                 line=dict(color="#F59E0B", width=2.0), hovertemplate="$%{y:,.2f}<extra>peak</extra>"))
    tr = r["trades"]
    if not tr.empty:
        fig.add_trace(go.Scatter(x=tr["BuyDate"], y=tr["BuyPrice"], mode="markers", name=f"Buy ({len(tr)})",
                                 marker=dict(symbol="triangle-up", size=13, color="#16A34A", line=dict(color="white", width=1.5)),
                                 hovertemplate="<b>Buy</b> %{x|%m/%d/%Y}<br>$%{y:,.2f}<extra></extra>"))
        sold = tr[tr["Status"] == "Closed"]
        if not sold.empty:
            fig.add_trace(go.Scatter(x=sold["SellDate"], y=sold["SellPrice"], mode="markers", name=f"Sell ({len(sold)})",
                                     marker=dict(symbol="triangle-down", size=13, color="#DC2626", line=dict(color="white", width=1.5)),
                                     customdata=sold["Return"].values,
                                     hovertemplate="<b>Sell</b> %{x|%m/%d/%Y}<br>$%{y:,.2f}<br>Trade %{customdata:+.1f}%<extra></extra>"))
        op = tr[tr["Status"] == "Open"]
        if not op.empty:
            fig.add_trace(go.Scatter(x=[r["end"]] * len(op), y=[float(p.iloc[-1])] * len(op), mode="markers",
                                     name=f"Open ({len(op)})", marker=dict(symbol="circle-open", size=15, color="#2563EB",
                                                                            line=dict(color="#2563EB", width=3)),
                                     hovertemplate="<b>Open position</b> marked at %{x|%m/%d/%Y}<br>$%{y:,.2f}<extra></extra>"))
    fig.update_layout(
        template="plotly_white", height=400, margin=dict(l=4, r=4, t=48, b=8), dragmode=False,
        font=dict(family='-apple-system,BlinkMacSystemFont,"Segoe UI",Roboto,Helvetica,Arial,sans-serif', size=12, color=INK),
        legend=dict(orientation="h", yanchor="bottom", y=1.0, x=0, xanchor="left", font=dict(size=10.5), bgcolor="rgba(0,0,0,0)"),
        hovermode="closest", paper_bgcolor="white", plot_bgcolor="white",
        xaxis=dict(showgrid=False, type="date", tickfont=dict(size=11, color=MUTED), fixedrange=True),
        yaxis=dict(type="log" if log else "linear", gridcolor="#e6ebf1", tickprefix="$", fixedrange=True,
                   tickformat=",.2~f", tickfont=dict(size=11, color=MUTED)))
    return fig


def equity_chart(r: dict, bh: dict, dca: dict | None, log: bool) -> go.Figure:
    eq = r["equity"]
    fig = make_subplots(rows=2, cols=1, shared_xaxes=True, row_heights=[0.68, 0.32], vertical_spacing=0.05)
    fig.add_trace(go.Scatter(x=eq.index, y=eq.values, name="Strategy equity", mode="lines", line=dict(color=BLUE, width=2.4),
                             hovertemplate="$%{y:,.0f}<extra>Strategy</extra>"), 1, 1)
    fig.add_trace(go.Scatter(x=bh["series"].index, y=bh["series"].values, name="Buy & hold", mode="lines",
                             line=dict(color="#F59E0B", width=1.8), hovertemplate="$%{y:,.0f}<extra>Buy & hold</extra>"), 1, 1)
    if dca is not None:
        dv = dca["portfolio"]["Value"]
        fig.add_trace(go.Scatter(x=dv.index, y=dv.values, name="Monthly DCA", mode="lines",
                                 line=dict(color="#94A3B8", width=1.6, dash="dash"),
                                 hovertemplate="$%{y:,.0f}<extra>Monthly DCA</extra>"), 1, 1)
    e = eq[eq > 0]
    dd = (e / e.cummax() - 1.0) * 100.0
    fig.add_trace(go.Scatter(x=dd.index, y=dd.values, name="Strategy drawdown", mode="lines", fill="tozeroy",
                             line=dict(color="#DC2626", width=1.2), fillcolor="rgba(220,38,38,0.18)",
                             hovertemplate="%{y:.1f}%<extra>Drawdown</extra>"), 2, 1)
    fig.update_layout(
        template="plotly_white", height=470, margin=dict(l=4, r=4, t=48, b=8), dragmode=False,
        font=dict(family='-apple-system,BlinkMacSystemFont,"Segoe UI",Roboto,Helvetica,Arial,sans-serif', size=12, color=INK),
        legend=dict(orientation="h", yanchor="bottom", y=1.0, x=0, xanchor="left", font=dict(size=10.5), bgcolor="rgba(0,0,0,0)"),
        hovermode="x unified", paper_bgcolor="white", plot_bgcolor="white")
    fig.update_xaxes(showgrid=False, tickfont=dict(size=11, color=MUTED), fixedrange=True)
    fig.update_yaxes(gridcolor="#e6ebf1", tickfont=dict(size=11, color=MUTED), fixedrange=True)
    fig.update_yaxes(type="log" if log else "linear", tickprefix="$", tickformat="~s", row=1, col=1)
    fig.update_yaxes(ticksuffix="%", tickformat=".0f", row=2, col=1)
    return fig


def trade_model(r: dict):
    tr = r["trades"].sort_values("BuyDate", ascending=False)
    header = ["Buy date", "Buy price", "Sell date", "Sell price", "Days held", "Return", "P&L", "Status"]
    body = []
    for _, t in tr.iterrows():
        good = t["Return"] > 0
        fill, fg = (GREEN_BG, GREEN_TX) if good else ((RED_BG, RED_TX) if t["Return"] < 0 else (None, INK))
        sell_d = t["SellDate"].strftime("%m/%d/%Y") if t["Status"] == "Closed" else "–"
        sell_p = px(t["SellPrice"]) if t["Status"] == "Closed" else f'{px(r["prices"].iloc[-1])} (mkt)'
        body.append([
            {"t": t["BuyDate"].strftime("%m/%d/%Y"), "fill": None, "fg": INK},
            {"t": px(t["BuyPrice"]), "fill": None, "fg": INK},
            {"t": sell_d, "fill": None, "fg": INK},
            {"t": sell_p, "fill": None, "fg": INK},
            {"t": f'{int(t["DaysHeld"])}', "fill": None, "fg": INK},
            {"t": pc(t["Return"]), "fill": fill, "fg": fg},
            {"t": usd(t["PnL"]), "fill": None, "fg": INK},
            {"t": "Open" if t["Status"] == "Open" else "Closed", "fill": None, "fg": BLUE if t["Status"] == "Open" else INK}])
    tot_fill, tot_fg = (GREEN_BG, GREEN_TX) if r["pnl"] > 0 else (RED_BG, RED_TX)
    summ = [[{"t": "Total", "fill": AVG_BG, "fg": NAVY}, {"t": f'{r["n_trades"]} trades', "fill": AVG_BG, "fg": NAVY},
             {"t": "", "fill": AVG_BG, "fg": NAVY}, {"t": "", "fill": AVG_BG, "fg": NAVY}, {"t": "", "fill": AVG_BG, "fg": NAVY},
             {"t": pc(r["avg_ret"]), "fill": AVG_BG, "fg": NAVY}, {"t": usd(r["pnl"]), "fill": tot_fill, "fg": tot_fg},
             {"t": f'{r["n_open"]} open', "fill": AVG_BG, "fg": NAVY}]]
    return header, body, summ
