
import time
import pandas as pd
import streamlit as st
from scanner import scan

st.set_page_config(page_title="Stock Momentum Hunter", page_icon="📈", layout="wide")
st.title("📈 Stock Momentum Hunter — No API Keys")
st.caption("Long setups only • Daily → 1H → 15M → 5M")

with st.sidebar:
    st.header("Scanner controls")
    st.success("No Alpaca account, keys, or Streamlit Secrets required.")
    max_candidates = st.slider("Stocks per scan", 10, 60, 30, 5)
    min_score = st.slider("Minimum displayed score", 0, 100, 65)
    min_price = st.number_input("Minimum stock price", 0.50, value=2.00, step=0.50)
    max_price = st.number_input("Maximum stock price", 1.00, value=75.00, step=5.00)
    min_dollar_volume_m = st.slider("Minimum average dollar volume ($M)", 1, 100, 10)
    custom = st.text_area("Priority tickers", placeholder="AAPL, PLTR, SOFI")
    auto = st.toggle("Auto-refresh", False)
    refresh_seconds = st.slider("Refresh every (seconds)", 120, 900, 300, 30)
    run = st.button("Run stock scan", type="primary", use_container_width=True)

if "stock_results" not in st.session_state:
    st.session_state.stock_results = pd.DataFrame()
if "stock_last_scan" not in st.session_state:
    st.session_state.stock_last_scan = None

should_scan = run or (
    auto and (
        st.session_state.stock_last_scan is None or
        time.time() - st.session_state.stock_last_scan >= refresh_seconds
    )
)

if should_scan:
    custom_symbols = [x.strip().upper() for x in custom.split(",") if x.strip()]
    with st.spinner("Downloading market data and scoring four timeframes..."):
        try:
            st.session_state.stock_results = scan(
                max_candidates=max_candidates,
                custom_symbols=custom_symbols,
                min_price=float(min_price),
                max_price=float(max_price),
                min_dollar_volume=float(min_dollar_volume_m) * 1_000_000,
            )
            st.session_state.stock_last_scan = time.time()
        except Exception as exc:
            st.exception(exc)

df = st.session_state.stock_results

if df.empty:
    st.info("Press **Run stock scan**. A full scan can take several minutes.")
else:
    shown = df[df["score"] >= min_score].copy()
    if shown.empty:
        st.warning("No stocks met the current score and price filters.")
    else:
        cols = st.columns(3)
        for col, (_, row) in zip(cols, shown.head(3).iterrows()):
            with col:
                st.metric(
                    f"{row['symbol']} • {row['grade']}",
                    f"{row['score']:.0f}/100",
                    f"{row['day_change_pct']:+.2f}% today",
                )
                st.caption(row["status"])

        st.subheader("Ranked bullish candidates")
        st.dataframe(
            shown,
            use_container_width=True,
            hide_index=True,
            column_config={
                "score": st.column_config.NumberColumn("Score", format="%.0f / 100"),
                "price": st.column_config.NumberColumn("Price", format="$%.2f"),
                "day_change_pct": st.column_config.NumberColumn("Today", format="%+.2f%%"),
                "dollar_volume": st.column_config.NumberColumn("Avg Dollar Volume", format="compact"),
                "distance_ema21_pct": st.column_config.NumberColumn(
                    "Distance from 15M EMA21", format="%+.2f%%"
                ),
            },
        )

        st.download_button(
            "Download scan as CSV",
            data=shown.to_csv(index=False).encode("utf-8"),
            file_name="stock_momentum_scan.csv",
            mime="text/csv",
        )

with st.expander("Important"):
    st.markdown("""
- Uses Yahoo Finance data through `yfinance`.
- Does not connect to Webull and does not place trades.
- Quotes may be delayed or temporarily unavailable.
- Confirm current price and chart conditions in Webull before entering.
- READY means the programmed conditions aligned, not a guaranteed winner.
""")

st.warning("Screening tool only—not investment advice or a promise of profit.")

if auto:
    time.sleep(1)
    st.rerun()
