import os
import time

import pandas as pd
import streamlit as st

from scanner import scan

st.set_page_config(
    page_title="Stock Momentum Hunter",
    page_icon="📈",
    layout="wide",
)

st.title("📈 Stock Momentum Hunter — Long Setups Only")
st.caption(
    "U.S. stocks • daily trend → 1-hour confirmation → 15-minute setup → "
    "5-minute entry"
)

def load_secret(name: str) -> str:
    try:
        return str(st.secrets.get(name, "")).strip()
    except Exception:
        return ""

os.environ["ALPACA_API_KEY"] = load_secret("ALPACA_API_KEY") or os.getenv("ALPACA_API_KEY", "")
os.environ["ALPACA_SECRET_KEY"] = load_secret("ALPACA_SECRET_KEY") or os.getenv("ALPACA_SECRET_KEY", "")

with st.sidebar:
    st.header("Scanner controls")
    st.info("This scanner finds candidates. It does not predict or guarantee a one-day gain.")
    max_candidates = st.slider("Candidate stocks per scan", 15, 75, 35, 5)
    min_score = st.slider("Minimum displayed score", 0, 100, 65)
    min_price = st.number_input("Minimum stock price", min_value=0.50, value=2.00, step=0.50)
    max_price = st.number_input("Maximum stock price", min_value=1.00, value=75.00, step=5.00)
    min_dollar_volume_m = st.slider("Minimum average dollar volume ($M)", 1, 100, 10)
    custom = st.text_area(
        "Extra ticker symbols",
        placeholder="AAPL, PLTR, SOFI",
        help="Comma-separated symbols to include in addition to market gainers.",
    )
    feed = st.selectbox(
        "Alpaca market-data feed",
        ["iex", "delayed_sip", "sip"],
        index=0,
        help="Availability depends on your Alpaca market-data plan.",
    )
    auto = st.toggle("Auto-refresh", False)
    refresh_seconds = st.slider("Refresh every (seconds)", 60, 900, 300, 30)
    run = st.button("Run stock scan", type="primary", use_container_width=True)

if "stock_results" not in st.session_state:
    st.session_state.stock_results = pd.DataFrame()
if "stock_last_scan" not in st.session_state:
    st.session_state.stock_last_scan = None

credentials_ready = bool(os.getenv("ALPACA_API_KEY") and os.getenv("ALPACA_SECRET_KEY"))
if not credentials_ready:
    st.error(
        "Add your Alpaca API credentials in Streamlit: Manage app → Settings → "
        "Secrets. Use:\n\n"
        'ALPACA_API_KEY = "your_key"\n'
        'ALPACA_SECRET_KEY = "your_secret"'
    )

should_scan = run or (
    auto
    and credentials_ready
    and (
        st.session_state.stock_last_scan is None
        or time.time() - st.session_state.stock_last_scan >= refresh_seconds
    )
)

if should_scan and credentials_ready:
    custom_symbols = [x.strip().upper() for x in custom.split(",") if x.strip()]
    with st.spinner("Scanning liquid U.S. stock candidates across four timeframes..."):
        try:
            st.session_state.stock_results = scan(
                max_candidates=max_candidates,
                custom_symbols=custom_symbols,
                feed=feed,
                min_price=float(min_price),
                max_price=float(max_price),
                min_dollar_volume=float(min_dollar_volume_m) * 1_000_000,
            )
            st.session_state.stock_last_scan = time.time()
        except Exception as exc:
            st.exception(exc)

df = st.session_state.stock_results
if df.empty:
    st.info("Add your Alpaca keys, then press **Run stock scan**.")
else:
    shown = df[df["score"] >= min_score].copy()

    if shown.empty:
        st.warning("No stocks met the current minimum score and filters.")
    else:
        top = shown.head(3)
        cols = st.columns(3)
        for col, (_, row) in zip(cols, top.iterrows()):
            with col:
                st.metric(
                    f"{row['symbol']} • {row['grade']}",
                    f"{row['score']:.0f}/100",
                    f"{row['day_change_pct']:+.2f}% today",
                )
                st.caption(row["status"])

        st.subheader("Ranked bullish stock candidates")
        visible = shown[
            [
                "symbol",
                "company",
                "status",
                "grade",
                "score",
                "price",
                "day_change_pct",
                "dollar_volume",
                "daily_trend",
                "hourly_confirmation",
                "setup_15m",
                "entry_5m",
                "rsi_15m",
                "rsi_5m",
                "distance_ema21_pct",
                "reasons",
            ]
        ].copy()

        st.dataframe(
            visible,
            use_container_width=True,
            hide_index=True,
            column_config={
                "symbol": "Ticker",
                "company": "Company",
                "status": "Action",
                "grade": "Grade",
                "score": st.column_config.NumberColumn("Score", format="%.0f / 100"),
                "price": st.column_config.NumberColumn("Price", format="$%.2f"),
                "day_change_pct": st.column_config.NumberColumn("Today", format="%+.2f%%"),
                "dollar_volume": st.column_config.NumberColumn(
                    "Avg Dollar Volume", format="compact"
                ),
                "daily_trend": st.column_config.NumberColumn("Daily / 25", format="%.0f"),
                "hourly_confirmation": st.column_config.NumberColumn("1H / 25", format="%.0f"),
                "setup_15m": st.column_config.NumberColumn("15M / 30", format="%.0f"),
                "entry_5m": st.column_config.NumberColumn("5M / 20", format="%.0f"),
                "rsi_15m": st.column_config.NumberColumn("15M RSI", format="%.1f"),
                "rsi_5m": st.column_config.NumberColumn("5M RSI", format="%.1f"),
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

with st.expander("How to use the scanner"):
    st.markdown(
        """
**READY** does not mean “buy automatically.” Verify the chart and define the loss
you are willing to accept before entering.

1. **Daily trend:** EMA 9 > 21 > 50 and bullish MACD.
2. **1-hour confirmation:** trend, RSI, and MACD agree.
3. **15-minute setup:** momentum is strengthening but not overextended.
4. **5-minute entry:** look for a controlled pullback or continuation trigger.
5. Avoid chasing stocks already far above the 15-minute EMA 21.

The scanner favors liquid stocks because cheap, low-volume shares may rise rapidly
but can also fall rapidly, gap, halt, or have large spreads.
"""
    )

st.warning(
    "Screening tool only—not investment advice or a promise of profit. Stocks can "
    "lose value, and aiming for large one-day percentage gains generally increases risk."
)

if auto and credentials_ready:
    time.sleep(1)
    st.rerun()
