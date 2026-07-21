from __future__ import annotations

import os
import time
from dataclasses import dataclass, asdict
from datetime import datetime, timedelta, timezone
from typing import Any, Iterable

import numpy as np
import pandas as pd
import requests

DATA_URL = "https://data.alpaca.markets"
TRADING_URL = "https://api.alpaca.markets"
REQUEST_TIMEOUT = 25

session = requests.Session()
session.headers.update({"User-Agent": "Stock-Momentum-Hunter/1.0"})


@dataclass
class StockResult:
    symbol: str
    company: str
    status: str
    grade: str
    score: float
    price: float
    day_change_pct: float
    volume: float
    dollar_volume: float
    daily_trend: float
    hourly_confirmation: float
    setup_15m: float
    entry_5m: float
    rsi_15m: float
    rsi_5m: float
    distance_ema21_pct: float
    reasons: str

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def _credentials() -> tuple[str, str]:
    key = os.getenv("ALPACA_API_KEY", "").strip()
    secret = os.getenv("ALPACA_SECRET_KEY", "").strip()
    if not key or not secret:
        raise RuntimeError(
            "Missing Alpaca API credentials. Add ALPACA_API_KEY and "
            "ALPACA_SECRET_KEY in Streamlit Secrets."
        )
    return key, secret


def _headers() -> dict[str, str]:
    key, secret = _credentials()
    return {
        "APCA-API-KEY-ID": key,
        "APCA-API-SECRET-KEY": secret,
    }


def get_json(url: str, params: dict[str, Any] | None = None) -> Any:
    response = session.get(
        url,
        params=params,
        headers=_headers(),
        timeout=REQUEST_TIMEOUT,
    )
    response.raise_for_status()
    return response.json()


def ema(series: pd.Series, length: int) -> pd.Series:
    return series.ewm(span=length, adjust=False, min_periods=length).mean()


def rsi(series: pd.Series, length: int = 14) -> pd.Series:
    delta = series.diff()
    gains = delta.clip(lower=0)
    losses = -delta.clip(upper=0)
    avg_gain = gains.ewm(alpha=1 / length, adjust=False, min_periods=length).mean()
    avg_loss = losses.ewm(alpha=1 / length, adjust=False, min_periods=length).mean()
    rs = avg_gain / avg_loss.replace(0, np.nan)
    return (100 - (100 / (1 + rs))).fillna(50)


def macd(series: pd.Series) -> tuple[pd.Series, pd.Series, pd.Series]:
    line = ema(series, 12) - ema(series, 26)
    signal = ema(line, 9)
    return line, signal, line - signal


def normalize_bars(rows: list[dict[str, Any]]) -> pd.DataFrame:
    if not rows:
        return pd.DataFrame()
    df = pd.DataFrame(rows).rename(
        columns={
            "t": "timestamp",
            "o": "open",
            "h": "high",
            "l": "low",
            "c": "close",
            "v": "volume",
            "n": "trades",
            "vw": "vwap",
        }
    )
    expected = ["timestamp", "open", "high", "low", "close", "volume"]
    if any(col not in df.columns for col in expected):
        return pd.DataFrame()
    df["timestamp"] = pd.to_datetime(df["timestamp"], utc=True, errors="coerce")
    for col in ["open", "high", "low", "close", "volume"]:
        df[col] = pd.to_numeric(df[col], errors="coerce")
    return (
        df.dropna(subset=expected)
        .drop_duplicates("timestamp")
        .sort_values("timestamp")
        .reset_index(drop=True)
    )


def get_bars(
    symbol: str,
    timeframe: str,
    days_back: int,
    feed: str = "iex",
    limit: int = 1000,
) -> pd.DataFrame:
    start = datetime.now(timezone.utc) - timedelta(days=days_back)
    payload = get_json(
        f"{DATA_URL}/v2/stocks/{symbol}/bars",
        {
            "timeframe": timeframe,
            "start": start.isoformat(),
            "limit": limit,
            "adjustment": "all",
            "feed": feed,
            "sort": "asc",
        },
    )
    return normalize_bars(payload.get("bars", []))


def get_assets() -> dict[str, str]:
    assets = get_json(
        f"{TRADING_URL}/v2/assets",
        {"status": "active", "asset_class": "us_equity"},
    )
    allowed_exchanges = {"NASDAQ", "NYSE", "AMEX", "ARCA", "BATS"}
    return {
        str(asset["symbol"]): str(asset.get("name") or asset["symbol"])
        for asset in assets
        if asset.get("tradable")
        and asset.get("exchange") in allowed_exchanges
        and "." not in str(asset.get("symbol", ""))
    }


def get_movers(top: int = 50) -> list[str]:
    try:
        payload = get_json(
            f"{DATA_URL}/v1beta1/screener/stocks/movers",
            {"top": min(max(top, 10), 100)},
        )
        gainers = payload.get("gainers", [])
        return [str(item["symbol"]) for item in gainers if item.get("symbol")]
    except Exception:
        return []


DEFAULT_LIQUID_SYMBOLS = [
    "AAPL", "AMD", "AMZN", "AVGO", "BAC", "COIN", "F", "GOOGL", "HOOD", "INTC",
    "META", "MSFT", "MU", "NFLX", "NVDA", "PLTR", "RIVN", "SOFI", "TSLA", "UBER",
    "MARA", "RIOT", "SNAP", "NIO", "LCID", "DKNG", "SHOP", "PYPL", "ROKU", "SQ",
]


def build_candidates(
    max_candidates: int = 50,
    custom_symbols: Iterable[str] | None = None,
) -> list[str]:
    symbols: list[str] = []
    symbols.extend(get_movers(max_candidates))
    if custom_symbols:
        symbols.extend(str(s).strip().upper() for s in custom_symbols if str(s).strip())
    symbols.extend(DEFAULT_LIQUID_SYMBOLS)

    output: list[str] = []
    seen: set[str] = set()
    for symbol in symbols:
        if symbol and symbol not in seen:
            seen.add(symbol)
            output.append(symbol)
        if len(output) >= max_candidates:
            break
    return output


def latest_indicators(df: pd.DataFrame) -> dict[str, float] | None:
    if len(df) < 55:
        return None
    close = df["close"]
    e9, e21, e50 = ema(close, 9), ema(close, 21), ema(close, 50)
    r = rsi(close)
    m, sig, hist = macd(close)
    i, prev = len(df) - 1, len(df) - 2
    values = [e9.iloc[i], e21.iloc[i], e50.iloc[i], r.iloc[i], m.iloc[i], sig.iloc[i]]
    if any(pd.isna(value) for value in values):
        return None
    return {
        "price": float(close.iloc[i]),
        "ema9": float(e9.iloc[i]),
        "ema21": float(e21.iloc[i]),
        "ema50": float(e50.iloc[i]),
        "rsi": float(r.iloc[i]),
        "macd": float(m.iloc[i]),
        "signal": float(sig.iloc[i]),
        "hist": float(hist.iloc[i]),
        "hist_prev": float(hist.iloc[prev]),
        "ema9_prev3": float(e9.iloc[max(0, i - 3)]),
        "ema21_prev3": float(e21.iloc[max(0, i - 3)]),
        "close_prev": float(close.iloc[prev]),
        "volume": float(df["volume"].iloc[i]),
        "avg_volume20": float(df["volume"].rolling(20).mean().iloc[i]),
        "high20": float(df["high"].shift(1).rolling(20).max().iloc[i]),
    }


def score_daily(ind: dict[str, float]) -> tuple[float, list[str]]:
    score = 0.0
    reasons: list[str] = []
    if ind["ema9"] > ind["ema21"] > ind["ema50"]:
        score += 15
        reasons.append("Daily EMA 9 > 21 > 50")
    if ind["ema9"] > ind["ema9_prev3"] and ind["ema21"] > ind["ema21_prev3"]:
        score += 5
        reasons.append("Daily EMA slopes rising")
    if ind["macd"] > ind["signal"] and ind["hist"] >= ind["hist_prev"]:
        score += 5
        reasons.append("Daily MACD bullish")
    return score, reasons


def score_hourly(ind: dict[str, float]) -> tuple[float, list[str]]:
    score = 0.0
    reasons: list[str] = []
    if ind["ema9"] > ind["ema21"] > ind["ema50"]:
        score += 14
        reasons.append("1H EMA alignment bullish")
    if 50 <= ind["rsi"] <= 70:
        score += 5
        reasons.append(f"1H RSI supportive ({ind['rsi']:.1f})")
    if ind["macd"] > ind["signal"] and ind["hist"] > ind["hist_prev"]:
        score += 6
        reasons.append("1H MACD strengthening")
    return score, reasons


def score_15m(ind: dict[str, float]) -> tuple[float, list[str]]:
    score = 0.0
    reasons: list[str] = []
    if ind["ema9"] > ind["ema21"] > ind["ema50"]:
        score += 12
        reasons.append("15M EMA alignment bullish")
    if ind["ema9"] > ind["ema9_prev3"] and ind["ema21"] > ind["ema21_prev3"]:
        score += 5
        reasons.append("15M EMA slopes rising")
    if 52 <= ind["rsi"] <= 68:
        score += 6
        reasons.append(f"15M RSI in continuation zone ({ind['rsi']:.1f})")
    if ind["macd"] > ind["signal"] and ind["hist"] > ind["hist_prev"]:
        score += 7
        reasons.append("15M MACD bullish and strengthening")
    return score, reasons


def score_5m(ind: dict[str, float]) -> tuple[float, list[str]]:
    score = 0.0
    reasons: list[str] = []
    if ind["ema9"] > ind["ema21"]:
        score += 7
        reasons.append("5M EMA 9 above EMA 21")
    if ind["price"] >= ind["ema9"] and ind["price"] <= ind["ema9"] * 1.015:
        score += 5
        reasons.append("5M price near EMA 9, not heavily chased")
    if 50 <= ind["rsi"] <= 67:
        score += 4
        reasons.append(f"5M RSI supportive ({ind['rsi']:.1f})")
    if ind["macd"] > ind["signal"] and ind["hist"] > ind["hist_prev"]:
        score += 4
        reasons.append("5M MACD trigger bullish")
    return score, reasons


def analyze_symbol(
    symbol: str,
    company: str,
    feed: str,
    min_price: float,
    max_price: float,
    min_dollar_volume: float,
) -> StockResult | None:
    daily = get_bars(symbol, "1Day", 180, feed, 250)
    hourly = get_bars(symbol, "1Hour", 45, feed, 500)
    m15 = get_bars(symbol, "15Min", 12, feed, 500)
    m5 = get_bars(symbol, "5Min", 6, feed, 600)

    d = latest_indicators(daily)
    h = latest_indicators(hourly)
    f15 = latest_indicators(m15)
    f5 = latest_indicators(m5)
    if not all([d, h, f15, f5]):
        return None

    price = f5["price"]
    if price < min_price or price > max_price:
        return None

    avg_daily_volume = float(daily["volume"].tail(20).mean())
    dollar_volume = price * avg_daily_volume
    if dollar_volume < min_dollar_volume:
        return None

    daily_score, daily_reasons = score_daily(d)
    hourly_score, hourly_reasons = score_hourly(h)
    setup_score, setup_reasons = score_15m(f15)
    entry_score, entry_reasons = score_5m(f5)
    score = daily_score + hourly_score + setup_score + entry_score

    distance = (price / f15["ema21"] - 1) * 100
    penalties: list[str] = []
    if distance > 4:
        score -= 12
        penalties.append(f"Extended {distance:.1f}% above 15M EMA 21")
    if f15["rsi"] > 75 or f5["rsi"] > 78:
        score -= 10
        penalties.append("Intraday RSI is overextended")
    if d["ema9"] <= d["ema21"] or h["ema9"] <= h["ema21"]:
        score -= 15
        penalties.append("Higher-timeframe EMA conflict")

    score = max(0.0, min(100.0, score))

    previous_close = float(daily["close"].iloc[-2]) if len(daily) > 1 else price
    day_change = (price / previous_close - 1) * 100

    if score >= 82 and entry_score >= 15 and distance <= 3:
        status, grade = "READY — verify chart and risk", "A"
    elif score >= 72 and entry_score < 15:
        status, grade = "WAIT — 5M entry incomplete", "B+"
    elif score >= 65:
        status, grade = "WATCH — developing", "B"
    elif distance > 4 or f15["rsi"] > 75:
        status, grade = "CAUTION — possibly chased", "C"
    else:
        status, grade = "SKIP", "D"

    reasons = daily_reasons + hourly_reasons + setup_reasons + entry_reasons + penalties
    return StockResult(
        symbol=symbol,
        company=company,
        status=status,
        grade=grade,
        score=score,
        price=price,
        day_change_pct=day_change,
        volume=avg_daily_volume,
        dollar_volume=dollar_volume,
        daily_trend=daily_score,
        hourly_confirmation=hourly_score,
        setup_15m=setup_score,
        entry_5m=entry_score,
        rsi_15m=f15["rsi"],
        rsi_5m=f5["rsi"],
        distance_ema21_pct=distance,
        reasons="; ".join(reasons),
    )


def scan(
    max_candidates: int = 40,
    custom_symbols: Iterable[str] | None = None,
    feed: str = "iex",
    min_price: float = 2,
    max_price: float = 100,
    min_dollar_volume: float = 10_000_000,
) -> pd.DataFrame:
    assets = get_assets()
    candidates = build_candidates(max_candidates, custom_symbols)
    rows: list[dict[str, Any]] = []

    for symbol in candidates:
        if symbol not in assets:
            continue
        try:
            result = analyze_symbol(
                symbol,
                assets[symbol],
                feed,
                min_price,
                max_price,
                min_dollar_volume,
            )
            if result:
                rows.append(result.to_dict())
            time.sleep(0.08)
        except Exception as exc:
            print(f"Skipped {symbol}: {exc}")

    if not rows:
        return pd.DataFrame()
    return (
        pd.DataFrame(rows)
        .sort_values(["score", "day_change_pct"], ascending=[False, False])
        .reset_index(drop=True)
    )
