import time

import pandas as pd
import streamlit as st

from intelligence import analyze_money_flow_proxy
from risk_engine import build_risk_plan
from scanner import scan_market
from webull_connector import (
    WebullConfigurationError,
    WebullConnectionError,
    credentials_status,
    test_webull_connection,
)

st.set_page_config(
    page_title="Hunter Intelligence 4.0",
    page_icon="🎯",
    layout="wide",
)
st.title("🎯 Hunter Intelligence 4.0")
st.caption(
    "Broad-market universe → live dashboard → multi-timeframe ranking → risk plan"
)

scan_tab, intelligence_tab, options_tab, history_tab, webull_tab = st.tabs(
    ["🌎 Market Scanner", "🧠 Market Intelligence", "🧾 Options Budget", "🕘 Scan History", "🔌 Webull"]
)

with scan_tab:
    st.subheader("Two-stage U.S. market scanner")
    st.write(
        "Hunter can now begin with thousands of U.S.-listed symbols. It runs a "
        "fast daily liquidity/trend filter first, then performs the expensive "
        "Daily → 1H → 15M → 5M analysis only on the strongest candidates."
    )

    left, right = st.columns([1, 2])
    with left:
        universe_mode = st.selectbox(
            "Scan universe",
            ["Quick liquid list", "All U.S.-listed stocks", "Custom watchlist"],
            index=1,
        )
        include_etfs = st.toggle("Include ETFs", True)
        custom = st.text_area(
            "Priority/custom tickers",
            placeholder="AAPL, PLTR, SOFI",
            help="Priority symbols are placed first in broad scans.",
        )
        universe_limit = st.slider(
            "Symbols entering the fast filter",
            100,
            8000,
            1000,
            100,
            help=(
                "A larger universe finds more opportunities but takes longer and "
                "uses more market-data requests."
            ),
            disabled=universe_mode == "Quick liquid list",
        )
        deep_scan_limit = st.slider(
            "Best candidates entering the four-timeframe scan",
            10,
            250,
            75,
            5,
        )
    with right:
        c1, c2 = st.columns(2)
        min_price = c1.number_input(
            "Minimum stock price", 0.50, value=10.00, step=0.50
        )
        max_price = c2.number_input(
            "Maximum stock price", 1.00, value=500.00, step=5.00
        )
        min_dollar_volume_m = st.slider(
            "Minimum 20-day average dollar volume ($M)", 1, 250, 20
        )
        min_score = st.slider("Minimum displayed Hunter score", 0, 100, 75)
        auto = st.toggle("Auto-refresh", False)
        refresh_seconds = st.slider(
            "Refresh every (seconds)", 300, 3600, 900, 300
        )
        run = st.button(
            "Run broad-market scan", type="primary", use_container_width=True
        )

    st.session_state.setdefault("stock_results", pd.DataFrame())
    st.session_state.setdefault("scan_stats", {})
    st.session_state.setdefault("stock_last_scan", None)
    st.session_state.setdefault("scan_history", [])
    st.session_state.setdefault("favorites", [])

    should_scan = run or (
        auto
        and (
            st.session_state.stock_last_scan is None
            or time.time() - st.session_state.stock_last_scan >= refresh_seconds
        )
    )

    if should_scan:
        custom_symbols = [
            item.strip().upper()
            for item in custom.replace("\n", ",").split(",")
            if item.strip()
        ]
        progress = st.progress(0, text="Preparing market universe...")

        def update_progress(value: float, message: str):
            progress.progress(min(1.0, max(0.0, value)), text=message)

        try:
            results, stats = scan_market(
                universe_mode=universe_mode,
                custom_symbols=custom_symbols,
                include_etfs=include_etfs,
                universe_limit=(
                    100 if universe_mode == "Quick liquid list" else universe_limit
                ),
                deep_scan_limit=deep_scan_limit,
                min_price=float(min_price),
                max_price=float(max_price),
                min_dollar_volume=float(min_dollar_volume_m) * 1_000_000,
                progress_callback=update_progress,
            )
            st.session_state.stock_results = results
            st.session_state.scan_stats = stats
            st.session_state.stock_last_scan = time.time()
            st.session_state.scan_history.insert(0, {
                "time": time.strftime("%Y-%m-%d %I:%M:%S %p"),
                "universe": stats.get("symbols_fast_filtered", 0),
                "deep_scanned": stats.get("deep_scanned", 0),
                "qualified": stats.get("qualified_results", 0),
                "top_symbol": results.iloc[0]["symbol"] if not results.empty else "None",
                "top_score": float(results.iloc[0]["score"]) if not results.empty else 0,
            })
            st.session_state.scan_history = st.session_state.scan_history[:20]
            progress.progress(1.0, text="Scan complete.")
        except Exception as exc:
            progress.empty()
            st.exception(exc)

    stats = st.session_state.scan_stats
    if stats:
        s1, s2, s3, s4 = st.columns(4)
        s1.metric("Listed universe", f"{stats.get('listed_count', 0):,}")
        s2.metric("Fast-filtered", f"{stats.get('symbols_fast_filtered', 0):,}")
        s3.metric("Deep-scanned", f"{stats.get('deep_scanned', 0):,}")
        s4.metric("Qualified", f"{stats.get('qualified_results', 0):,}")
        st.caption(f"Universe source: {stats.get('source', 'Unknown')}")
        if stats.get("fallback_used"):
            st.warning(
                "The live symbol directory was unavailable, so Hunter used its "
                "built-in fallback list. " + stats.get("warning", "")
            )

    if stats:
        st.subheader("Scan Dashboard")
        d1, d2, d3, d4, d5 = st.columns(5)
        d1.metric("Listed universe", f"{stats.get('listed_count', 0):,}")
        d2.metric("Fast-filtered", f"{stats.get('symbols_fast_filtered', 0):,}")
        d3.metric("Passed filter", f"{stats.get('passed_fast_filter', 0):,}")
        d4.metric("Deep-scanned", f"{stats.get('deep_scanned', 0):,}")
        d5.metric("Qualified", f"{stats.get('qualified_results', 0):,}")

    df = st.session_state.stock_results
    if df.empty:
        st.info("Run the scanner to create a ranked result list.")
    else:
        shown = df[df["score"] >= min_score].copy()
        if shown.empty:
            st.warning("No stocks met the selected Hunter score.")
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

            st.subheader("Top Hunter candidates")
            top_cards = shown.head(9)
            for start in range(0, len(top_cards), 3):
                card_cols = st.columns(3)
                for card_col, (_, card_row) in zip(card_cols, top_cards.iloc[start:start+3].iterrows()):
                    with card_col:
                        st.markdown(f"### {card_row['symbol']} • {card_row['grade']}")
                        st.metric("Hunter Score", f"{card_row['score']:.0f}/100", f"{card_row['day_change_pct']:+.2f}% today")
                        st.caption(card_row['status'])
                        if st.button(f"⭐ Favorite {card_row['symbol']}", key=f"fav_{card_row['symbol']}_{start}"):
                            if card_row['symbol'] not in st.session_state.favorites:
                                st.session_state.favorites.append(card_row['symbol'])

            if st.session_state.favorites:
                st.info("⭐ Favorites: " + ", ".join(st.session_state.favorites))

            st.subheader("Ranked candidates")
            st.dataframe(
                shown,
                use_container_width=True,
                hide_index=True,
                column_config={
                    "score": st.column_config.NumberColumn(
                        "Hunter Score", format="%.0f / 100"
                    ),
                    "prefilter_score": st.column_config.NumberColumn(
                        "Fast-filter score", format="%.1f"
                    ),
                    "price": st.column_config.NumberColumn(
                        "Price", format="$%.2f"
                    ),
                    "dollar_volume": st.column_config.NumberColumn(
                        "Avg Dollar Volume", format="compact"
                    ),
                },
            )
            st.download_button(
                "Download scan as CSV",
                shown.to_csv(index=False).encode("utf-8"),
                "hunter_market_scan.csv",
                "text/csv",
            )

    with st.expander("What “All U.S.-listed stocks” means"):
        st.markdown(
            """
Hunter downloads the Nasdaq Trader symbol directories for Nasdaq and other
U.S. exchanges, then removes test issues and duplicates. This creates a broad
U.S.-listed-stock universe.

It is **not yet an exact Webull-tradable-security directory**. A listed symbol
may be unsupported, restricted, inactive, or lack options in your Webull
account. The Options Engine will later verify Webull availability before
ranking a contract.
"""
        )

with intelligence_tab:
    st.subheader("Money-flow and participation analysis")
    st.warning(
        "This tab currently uses an OHLCV pressure proxy—not true Level 2 or "
        "tick-by-tick order flow."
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
        st.metric(
            "Price vs VWAP",
            f"{flow['vwap_distance_pct']:+.2f}%",
            flow["signal"],
        )
        st.caption(flow["warning"])
        st.json(flow)

with options_tab:
    st.subheader("Budget-aware options risk plan")
    st.caption("Planning only. This version does not submit a contract.")
    account_size = st.number_input(
        "Account or strategy budget ($)", 0.0, value=100.0, step=25.0
    )
    reserve_pct = st.slider("Cash reserve (%)", 0, 90, 20)
    risk_pct = st.slider("Maximum planned risk per trade (%)", 1, 10, 2)
    daily_loss_pct = st.slider("Daily stop (%)", 1, 20, 5)
    contract_pct = st.slider(
        "Maximum account allocation to one contract (%)", 5, 100, 25
    )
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
        f"A ${plan.max_contract_cost:,.2f} maximum contract cost corresponds "
        f"to an option premium near ${plan.max_contract_cost / 100:,.2f}, "
        "before fees and price movement."
    )
    st.json(plan.to_dict())

with history_tab:
    st.subheader("Recent scan history")
    if not st.session_state.get("scan_history"):
        st.info("Completed scans will appear here during this app session.")
    else:
        history_df = pd.DataFrame(st.session_state.scan_history)
        st.dataframe(history_df, use_container_width=True, hide_index=True)
        st.download_button("Download history as CSV", history_df.to_csv(index=False).encode("utf-8"), "hunter_scan_history.csv", "text/csv")
    st.caption("History is session-based in this release. Persistent database storage comes next.")

with webull_tab:
    st.subheader("Webull PaperTrade connection")
    st.write(
        "This release tests authentication and retrieves authorized accounts. "
        "It contains no order-submission function."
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

    if st.button(
        "Test Webull Paper Connection",
        type="primary",
        disabled=not status["ready"],
    ):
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

st.warning(
    "Research and screening tool only—not investment advice or a promise of profit."
)

if auto:
    time.sleep(1)
    st.rerun()
