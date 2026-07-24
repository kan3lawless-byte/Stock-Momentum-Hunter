import time

import pandas as pd
import streamlit as st

from intelligence import analyze_money_flow_proxy
from risk_engine import build_risk_plan
from scanner import scan
from webull_connector import (
    WebullConfigurationError,
    WebullConnectionError,
    credentials_status,
    test_webull_connection,
)

st.set_page_config(page_title="Hunter Intelligence", page_icon="🎯", layout="wide")
st.title("🎯 Hunter Intelligence — Stocks, Options & Webull")
st.caption("Opportunity ranking → market intelligence → risk plan → paper execution")

scan_tab, intelligence_tab, options_tab, webull_tab = st.tabs(
    ["📊 Stock Scanner", "🧠 Market Intelligence", "🧾 Options Budget", "🔌 Webull"]
)

with scan_tab:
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

    st.session_state.setdefault("stock_results", pd.DataFrame())
    st.session_state.setdefault("stock_last_scan", None)

    should_scan = run or (
        auto
        and (
            st.session_state.stock_last_scan is None
            or time.time() - st.session_state.stock_last_scan >= refresh_seconds
        )
    )

    if should_scan:
        custom_symbols = [item.strip().upper() for item in custom.split(",") if item.strip()]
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
            st.warning("No stocks met the current filters.")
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
                shown.to_csv(index=False).encode("utf-8"),
                "stock_momentum_scan.csv",
                "text/csv",
            )

with intelligence_tab:
    st.subheader("Money-flow and participation analysis")
    st.warning(
        "Until your Webull OpenAPI market-data subscription is confirmed, this tab uses "
        "a clearly labeled OHLCV pressure proxy—not true Level 2 or tick order flow."
    )
    symbol = st.text_input("Ticker", "AAPL", key="flow_symbol").strip().upper()
    if st.button("Analyze participation", type="primary"):
        try:
            with st.spinner(f"Analyzing {symbol}..."):
                st.session_state.flow_result = analyze_money_flow_proxy(symbol)
        except Exception as exc:
            st.error(str(exc))

    flow = st.session_state.get("flow_result")
    if flow:
        c1, c2, c3, c4 = st.columns(4)
        c1.metric("Buyer share proxy", f"{flow['buyer_share_pct']:.1f}%")
        c2.metric("Seller share proxy", f"{flow['seller_share_pct']:.1f}%")
        c3.metric("Pressure score", f"{flow['pressure_score']:.0f}/100")
        c4.metric("Volume acceleration", f"{flow['volume_acceleration']:.2f}×")
        st.metric("Price vs VWAP", f"{flow['vwap_distance_pct']:+.2f}%", flow["signal"])
        st.caption(flow["warning"])
        st.json(flow)

    st.markdown(
        """
**Planned Webull upgrade after subscription verification:** stock tick data, snapshots,
order-book quotes, footprint/order-flow records, real-time streaming, option snapshots,
and option tick records. The app will keep these separate from candle-based estimates.
"""
    )

with options_tab:
    st.subheader("Budget-aware options risk plan")
    st.caption("Planning only. This version does not recommend or submit a contract.")
    account_size = st.number_input("Account or strategy budget ($)", 0.0, value=100.0, step=25.0)
    reserve_pct = st.slider("Cash reserve (%)", 0, 90, 20)
    risk_pct = st.slider("Maximum planned risk per trade (%)", 1, 10, 2)
    daily_loss_pct = st.slider("Daily stop (%)", 1, 20, 5)
    contract_pct = st.slider("Maximum account allocation to one contract (%)", 5, 100, 25)
    max_open = st.slider("Maximum simultaneous positions", 1, 5, 1)

    plan = build_risk_plan(
        account_size,
        reserve_pct,
        risk_pct,
        daily_loss_pct,
        contract_pct,
        max_open,
    )
    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Reserved cash", f"${plan.reserved_cash:,.2f}")
    c2.metric("Tradable cash", f"${plan.tradable_cash:,.2f}")
    c3.metric("Max contract cost", f"${plan.max_contract_cost:,.2f}")
    c4.metric("Daily stop", f"${plan.max_daily_loss:,.2f}")
    st.info(
        f"At a 100-share option multiplier, a ${plan.max_contract_cost:,.2f} maximum "
        f"contract cost corresponds to an option premium near "
        f"${plan.max_contract_cost / 100:,.2f}, before fees and price movement."
    )
    st.json(plan.to_dict())

with webull_tab:
    st.subheader("Webull PaperTrade connection")
    st.write(
        "This release tests authentication and retrieves the accounts available to your "
        "API application. It contains no order-submission function."
    )
    status = credentials_status()
    c1, c2, c3 = st.columns(3)
    c1.metric("App Key", "Detected" if status["app_key"] else "Missing")
    c2.metric("App Secret", "Detected" if status["app_secret"] else "Missing")
    c3.metric("Environment", status["environment"].upper())

    if status["ready"]:
        st.success("Credentials detected securely in Streamlit Secrets.")
    else:
        st.error("Add WEBULL_APP_KEY and WEBULL_APP_SECRET to Streamlit Secrets.")

    if st.button("Test Webull Paper Connection", type="primary", disabled=not status["ready"]):
        with st.spinner("Contacting Webull..."):
            try:
                st.session_state.webull_test = test_webull_connection()
            except (WebullConfigurationError, WebullConnectionError) as exc:
                st.error(str(exc))
            except Exception as exc:
                st.exception(exc)

    result = st.session_state.get("webull_test")
    if result:
        st.success("Webull responded successfully.")
        st.write(f"Endpoint: `{result['endpoint']}`")
        st.json(result.get("accounts", []))

    st.error("LIVE ORDER SUBMISSION: LOCKED")
    st.markdown(
        """
**Next gated steps after the connection succeeds:**

1. Identify the correct PaperTrade account.
2. Read balances, positions, and open orders.
3. Confirm your OpenAPI market-data subscriptions.
4. Retrieve option chains, snapshots, tick records, and liquidity fields.
5. Rank contracts by budget, spread, liquidity, DTE, Greeks, and underlying setup.
6. Add paper-order preview, then a separate manual confirmation.
"""
    )

st.warning("Research and screening tool only—not investment advice or a promise of profit.")

if auto:
    time.sleep(1)
    st.rerun()
