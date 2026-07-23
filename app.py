import time
import pandas as pd
import streamlit as st

from scanner import scan
from webull_connector import (
    WebullConfigurationError,
    WebullConnectionError,
    credentials_status,
    test_webull_connection,
)

st.set_page_config(page_title="Stock Momentum Options Hunter", page_icon="📈", layout="wide")
st.title("📈 Stock Momentum Options Hunter")
st.caption("Stock scanner + secure Webull PaperTrade connection")

scanner_tab, webull_tab = st.tabs(["📊 Stock Scanner", "🔌 Webull Connection"])

with scanner_tab:
    st.info("Long-stock momentum scanner • Daily → 1H → 15M → 5M")

    with st.sidebar:
        st.header("Scanner controls")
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
            st.dataframe(shown, use_container_width=True, hide_index=True)
            st.download_button(
                "Download scan as CSV",
                data=shown.to_csv(index=False).encode("utf-8"),
                file_name="stock_momentum_scan.csv",
                mime="text/csv",
            )

    with st.expander("Scanner notes"):
        st.markdown("""
- The scanner currently uses Yahoo Finance through `yfinance`.
- Webull is not yet used as the scanner's candle-data source.
- Confirm current prices and chart conditions before entering a trade.
- READY means the programmed conditions aligned—not a guaranteed winner.
""")

with webull_tab:
    st.subheader("Webull PaperTrade connection")
    st.write(
        "This first version only tests authentication and retrieves the accounts "
        "available to your API application. It does **not** submit, modify, or cancel orders."
    )

    status = credentials_status()
    c1, c2, c3 = st.columns(3)
    c1.metric("App Key", "Detected" if status["app_key"] else "Missing")
    c2.metric("App Secret", "Detected" if status["app_secret"] else "Missing")
    c3.metric("Environment", status["environment"].upper())

    if not status["ready"]:
        st.error("Webull credentials were not detected. Add them to Streamlit Secrets and reboot.")
    else:
        st.success("Credentials detected securely in Streamlit Secrets.")

    st.warning("Never place your real App Key or App Secret in GitHub files or screenshots.")

    connect = st.button(
        "Test Webull Paper Connection",
        type="primary",
        disabled=not status["ready"],
    )

    if connect:
        with st.spinner("Contacting Webull. Check your Webull app for a verification request..."):
            try:
                st.session_state.webull_test = test_webull_connection()
            except WebullConfigurationError as exc:
                st.error(str(exc))
            except WebullConnectionError as exc:
                st.error(str(exc))
            except Exception as exc:
                st.exception(exc)

    result = st.session_state.get("webull_test")
    if result:
        st.success("Webull responded successfully.")
        st.write(f"Endpoint: `{result['endpoint']}`")
        accounts = result.get("accounts", [])
        if accounts:
            st.subheader("Authorized accounts")
            st.json(accounts)
        else:
            st.warning("Authentication worked, but Webull returned no accounts.")

    st.divider()
    st.subheader("Trading safety lock")
    st.error("LIVE ORDER SUBMISSION: LOCKED")
    st.markdown("""
This release contains no order-submission function. After the connection test works,
the next stage will add paper balances, positions, option chains, budget-aware contract
grading, and paper order previews.
""")

st.warning("Screening and integration tool only—not investment advice or a promise of profit.")

if auto:
    time.sleep(1)
    st.rerun()
