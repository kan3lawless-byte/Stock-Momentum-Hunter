from __future__ import annotations

import numpy as np
import pandas as pd
import yfinance as yf


def _download(symbol: str, period: str = "5d", interval: str = "5m") -> pd.DataFrame:
    df = yf.download(
        symbol,
        period=period,
        interval=interval,
        auto_adjust=True,
        progress=False,
        threads=False,
        prepost=False,
        timeout=20,
    )
    if df is None or df.empty:
        return pd.DataFrame()
    if isinstance(df.columns, pd.MultiIndex):
        df.columns = df.columns.get_level_values(0)
    df.columns = [str(c).lower().replace(" ", "_") for c in df.columns]
    required = {"open", "high", "low", "close", "volume"}
    if not required.issubset(df.columns):
        return pd.DataFrame()
    return df.dropna(subset=list(required)).copy()


def analyze_money_flow_proxy(symbol: str) -> dict:
    """Estimate participation from OHLCV until subscribed Webull order flow is enabled.

    This is deliberately labeled a proxy. It is not Level 2 order-book data and does
    not identify actual institutional buyers or sellers.
    """
    df = _download(symbol)
    if len(df) < 30:
        raise ValueError(f"Not enough intraday data for {symbol}.")

    typical = (df["high"] + df["low"] + df["close"]) / 3
    signed_volume = np.where(df["close"] >= df["open"], df["volume"], -df["volume"])
    recent = df.tail(24)
    recent_signed = signed_volume[-24:]

    buy_volume = float(recent.loc[recent["close"] >= recent["open"], "volume"].sum())
    sell_volume = float(recent.loc[recent["close"] < recent["open"], "volume"].sum())
    total_directional = buy_volume + sell_volume
    buyer_share = 50.0 if total_directional == 0 else 100 * buy_volume / total_directional
    seller_share = 100 - buyer_share

    volume_baseline = float(df["volume"].tail(78).mean()) or 1.0
    volume_acceleration = float(recent["volume"].tail(6).mean() / volume_baseline)

    vwap = float((typical * df["volume"]).tail(78).sum() / max(df["volume"].tail(78).sum(), 1))
    price = float(df["close"].iloc[-1])
    vwap_distance_pct = (price / vwap - 1) * 100 if vwap else 0.0

    net_signed_ratio = float(np.sum(recent_signed) / max(np.sum(np.abs(recent_signed)), 1))
    pressure_score = max(0.0, min(100.0, 50 + 50 * net_signed_ratio))

    if pressure_score >= 65 and vwap_distance_pct >= 0:
        signal = "BUYER PRESSURE PROXY"
    elif pressure_score <= 35 and vwap_distance_pct <= 0:
        signal = "SELLER PRESSURE PROXY"
    else:
        signal = "MIXED / BALANCED"

    return {
        "symbol": symbol.upper(),
        "price": round(price, 4),
        "vwap": round(vwap, 4),
        "vwap_distance_pct": round(vwap_distance_pct, 2),
        "buyer_share_pct": round(buyer_share, 1),
        "seller_share_pct": round(seller_share, 1),
        "pressure_score": round(pressure_score, 1),
        "volume_acceleration": round(volume_acceleration, 2),
        "signal": signal,
        "data_source": "Yahoo Finance OHLCV proxy",
        "warning": (
            "This estimates candle-based pressure. It is not Webull tick, footprint, "
            "time-and-sales, or Level 2 order-book data."
        ),
    }
