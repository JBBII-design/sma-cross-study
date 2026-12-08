import streamlit as st
import yfinance as yf
import pandas as pd
import numpy as np
import matplotlib.pyplot as plt
from datetime import datetime
from zoneinfo import ZoneInfo
import io
import re
import html

st.set_page_config(page_title="50/200 SMA Cross Study", layout="wide")

st.title("50/200 SMA Cross Study")
st.caption("Simple personal research tool — Golden & Death crosses with forward returns and max drawdown")

# Cache each ticker's prices for about 1 day so repeat views are fast and Yahoo isn't hit too often.
@st.cache_data(ttl=86400, show_spinner=False)
def load_prices(ticker: str) -> pd.Series:
    df = yf.download(ticker, start="2010-01-01", progress=False, auto_adjust=False)
    if df is None or df.empty or "Close" not in df.columns.get_level_values(0):
        # Raise (instead of returning empty) so a failed download is not cached for a day.
        raise ValueError("no data")
    prices = df["Close"].squeeze()
    if isinstance(prices, pd.DataFrame):
        prices = prices.iloc[:, 0]
    prices = prices.dropna()
    if prices.empty:
        raise ValueError("no data")
    return prices


def build_html_table(cols, cell_text) -> str:
    """Same table as the PNG, as HTML with the same blue header and green/red cells.

    Uses inline styles only: Streamlit strips <style> blocks from markdown.
    The table is wider than an iPhone screen, so the wrapper scrolls sideways,
    and Rank / Date / Type stay pinned on the left while swiping.
    """
    base = ("border-right:1px solid #9a9a9a;border-bottom:1px solid #9a9a9a;"
            "padding:6px 8px;text-align:center;color:#111;")
    pin_left = {0: "left:0;", 1: "left:44px;", 2: "left:140px;"}

    def cell(tag, text, r_idx, c_idx):
        style = base
        if c_idx == 0:
            style += "border-left:1px solid #9a9a9a;"
        if r_idx == 0:
            style += "border-top:1px solid #9a9a9a;background:#1f4e79;color:#fff;font-weight:700;"
        else:
            style += "background:#fff;"  # keep cells white in Streamlit dark mode
        if r_idx > 0 and c_idx >= 3 and text not in ("—", ""):
            try:
                val = float(text.replace("%", ""))
                if c_idx < 7:
                    style += "background:#c6efce;" if val > 0 else ("background:#ffc7ce;" if val < 0 else "")
                elif val < -10:
                    style += "background:#ffc7ce;"
            except ValueError:
                pass
        if c_idx < 3:
            style += f"position:sticky;{pin_left[c_idx]}z-index:{2 if r_idx == 0 else 1};"
        return f'<{tag} style="{style}">{html.escape(str(text))}</{tag}>'

    head = "<tr>" + "".join(cell("th", c, 0, i) for i, c in enumerate(cols)) + "</tr>"
    body = "".join(
        "<tr>" + "".join(cell("td", v, r + 1, i) for i, v in enumerate(row)) + "</tr>"
        for r, row in enumerate(cell_text)
    )
    return (
        '<div style="overflow-x:auto;-webkit-overflow-scrolling:touch;margin:0.5rem 0;">'
        '<table style="border-collapse:separate;border-spacing:0;font-size:15px;white-space:nowrap;width:100%;">'
        f"<thead>{head}</thead><tbody>{body}</tbody></table></div>"
    )


col1, col2, col3 = st.columns(3)
with col1:
    ticker = st.text_input("Ticker", value="TSLA").upper().strip()
with col2:
    cross_type = st.selectbox("Cross Type", ["both", "golden", "death"])
with col3:
    top_n = st.slider("Number of events", 5, 30, 15)

if st.button("Generate Table", type="primary"):
    st.session_state.pop("result_png", None)
    if not ticker:
        st.error("Please enter a ticker.")
        st.stop()
    if not re.fullmatch(r"[A-Z0-9.\-^=]{1,15}", ticker):
        st.error("That doesn't look like a ticker. Try something like TSLA.")
        st.stop()

    with st.spinner("Fetching data and calculating..."):
        try:
            try:
                prices = load_prices(ticker)
            except Exception:
                st.error(
                    f"Couldn't get price data for {ticker} right now. "
                    "Check the ticker symbol, or try again in a few minutes "
                    "(the free data source sometimes limits requests)."
                )
                st.stop()

            if len(prices) < 250:
                st.error("Not enough historical data for this ticker.")
                st.stop()

            sma50 = prices.rolling(50).mean()
            sma200 = prices.rolling(200).mean()
            golden = (sma50 > sma200) & (sma50.shift(1) <= sma200.shift(1))
            death = (sma50 < sma200) & (sma50.shift(1) >= sma200.shift(1))

            dates, types = [], []
            if cross_type in ("golden", "both"):
                dates.extend(golden.index[golden])
                types.extend(["Golden"] * int(golden.sum()))
            if cross_type in ("death", "both"):
                dates.extend(death.index[death])
                types.extend(["Death"] * int(death.sum()))

            events = pd.DataFrame({"Date": dates, "Type": types})
            events = events.sort_values("Date", ascending=False).head(top_n).reset_index(drop=True)

            if events.empty:
                st.warning("No crosses found.")
                st.stop()

            horizons = [63, 126, 252, 504]
            labels = ["3-Month", "6-Month", "1-Year", "2-Year"]

            rows = []
            for _, row in events.iterrows():
                future = prices.loc[prices.index >= row["Date"]]
                if len(future) < 2:
                    continue
                start = future.iloc[0]
                rets = {}
                max_dd = 0.0
                peak = start
                for h, lab in zip(horizons, labels):
                    rets[lab] = (future.iloc[h] / start - 1) * 100 if len(future) > h else np.nan
                for p in future.iloc[1:max(horizons)+1]:
                    peak = max(peak, p)
                    dd = (p / peak - 1) * 100
                    if dd < max_dd:
                        max_dd = dd
                rec = {"Date": row["Date"], "Type": row["Type"], "Max DD": max_dd, **rets}
                rows.append(rec)

            result = pd.DataFrame(rows)
            result.insert(0, "Rank", range(1, len(result)+1))

            fig, ax = plt.subplots(figsize=(14, max(6, len(result)*0.4 + 1.5)))
            ax.axis("off")
            title = f"50/200 SMA {cross_type.title()} Crosses on {ticker} — Forward Price Returns"
            ax.set_title(title, fontsize=14, fontweight="bold", pad=12)

            cols = ["Rank", "Date", "Type"] + labels + ["Max DD"]
            cell_text = []
            for _, r in result.iterrows():
                cell_text.append([
                    int(r["Rank"]),
                    r["Date"].strftime("%m/%d/%Y"),
                    r["Type"],
                    f"{r['3-Month']:.1f}%" if pd.notna(r["3-Month"]) else "—",
                    f"{r['6-Month']:.1f}%" if pd.notna(r["6-Month"]) else "—",
                    f"{r['1-Year']:.1f}%" if pd.notna(r["1-Year"]) else "—",
                    f"{r['2-Year']:.1f}%" if pd.notna(r["2-Year"]) else "—",
                    f"{r['Max DD']:.1f}%" if pd.notna(r["Max DD"]) else "—"
                ])

            avg = result[labels + ["Max DD"]].mean()
            cell_text.append(["Avg", "", ""] + [f"{avg[l]:.1f}%" if pd.notna(avg[l]) else "—" for l in labels + ["Max DD"]])

            table = ax.table(cellText=cell_text, colLabels=cols, cellLoc="center", loc="center", bbox=[0, 0.02, 1, 0.9])
            table.auto_set_font_size(False)
            table.set_fontsize(9)
            table.scale(1, 1.5)

            for i in range(len(cols)):
                table[(0, i)].set_facecolor("#1f4e79")
                table[(0, i)].set_text_props(color="white", weight="bold")

            green, red = "#c6efce", "#ffc7ce"
            for r_idx in range(1, len(cell_text)+1):
                for c_idx in range(3, 8):
                    cell = table[(r_idx, c_idx)]
                    txt = cell.get_text().get_text()
                    if txt not in ("—", ""):
                        try:
                            val = float(txt.replace("%", ""))
                            if c_idx < 7 and val > 0:
                                cell.set_facecolor(green)
                            elif c_idx < 7 and val < 0:
                                cell.set_facecolor(red)
                            elif c_idx == 7 and val < -10:
                                cell.set_facecolor(red)
                        except:
                            pass

            footer = f"Data via yfinance | Price returns (trading days, no dividends) | Generated {datetime.now(ZoneInfo('America/New_York')).strftime('%m/%d/%Y')}"
            fig.text(0.5, 0.01, footer, ha="center", fontsize=8, style="italic")

            buf = io.BytesIO()
            fig.savefig(buf, format="png", dpi=150, bbox_inches="tight", facecolor="white")
            plt.close(fig)
            # Keep the result so it stays on screen after the Download button causes a rerun.
            st.session_state["result_png"] = buf.getvalue()
            st.session_state["result_ticker"] = ticker
            st.session_state["result_html"] = build_html_table(cols, cell_text)

        except Exception as e:
            st.error(f"Something went wrong while building the table: {e}")

if "result_png" in st.session_state:
    # On-screen table: real HTML text, so it stays sharp and readable on an iPhone.
    # The first three columns stay pinned while swiping sideways.
    st.markdown(st.session_state["result_html"], unsafe_allow_html=True)
    st.download_button(
        "Download Image",
        st.session_state["result_png"],
        f"{st.session_state['result_ticker']}_50_200_crosses.png",
        "image/png",
        on_click="ignore",
    )
    st.success("Done. Swipe the table sideways to see every column. Download saves it as an image.")

st.markdown("---")
st.caption("Personal research tool only. Not investment advice.")
