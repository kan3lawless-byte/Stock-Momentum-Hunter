
from __future__ import annotations

import time
from dataclasses import dataclass, asdict
from typing import Any, Iterable

import numpy as np
import pandas as pd
import yfinance as yf


@dataclass
class StockResult:
    symbol: str
    status: str
    grade: str
    score: float
    price: float
    day_change_pct: float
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


DEFAULT_SYMBOLS = [
    "AAPL","AMD","AMZN","AVGO","BAC","COIN","F","GOOGL","HOOD","INTC",
    "META","MSFT","MU","NFLX","NVDA","PLTR","RIVN","SOFI","TSLA","UBER",
    "MARA","RIOT","SNAP","NIO","LCID","DKNG","SHOP","PYPL","ROKU","SQ",
    "ARM","SMCI","XOM","CVX","JPM","WFC","PFE","MRNA","GME","AMC",
    "RDDT","CRWD","NET","ORCL","QCOM","DIS","WMT","COST","BA","DAL",
    "AAL","CCL","RBLX","UPST","AFRM","PATH","AI","IONQ","QBTS","SOUN","BBAI"
]


def ema(series: pd.Series, length: int) -> pd.Series:
    return series.ewm(span=length, adjust=False, min_periods=length).mean()


def rsi(series: pd.Series, length: int = 14) -> pd.Series:
    delta = series.diff()
    gains = delta.clip(lower=0)
    losses = -delta.clip(upper=0)
    avg_gain = gains.ewm(alpha=1 / length, adjust=False, min_periods=length).mean()
    avg_loss = losses.ewm(alpha=1 / length, adjust=False, min_periods=length).mean()
    rs = avg_gain / avg_loss.replace(0, np.nan)
    return (100 - 100 / (1 + rs)).fillna(50)


def macd(series: pd.Series):
    line = ema(series, 12) - ema(series, 26)
    signal = ema(line, 9)
    return line, signal, line - signal


def clean(df: pd.DataFrame) -> pd.DataFrame:
    if df is None or df.empty:
        return pd.DataFrame()
    if isinstance(df.columns, pd.MultiIndex):
        df.columns = df.columns.get_level_values(0)
    df = df.rename(columns={c: str(c).lower().replace(" ", "_") for c in df.columns})
    needed = ["open", "high", "low", "close", "volume"]
    if any(c not in df.columns for c in needed):
        return pd.DataFrame()
    for c in needed:
        df[c] = pd.to_numeric(df[c], errors="coerce")
    return df.dropna(subset=needed).sort_index().reset_index(drop=False)


def get_bars(symbol: str, period: str, interval: str) -> pd.DataFrame:
    try:
        return clean(yf.download(
            symbol,
            period=period,
            interval=interval,
            auto_adjust=True,
            progress=False,
            threads=False,
            prepost=False,
            timeout=20,
        ))
    except Exception:
        return pd.DataFrame()


def indicators(df: pd.DataFrame):
    if len(df) < 55:
        return None
    close = df["close"]
    e9, e21, e50 = ema(close, 9), ema(close, 21), ema(close, 50)
    rs = rsi(close)
    m, s, h = macd(close)
    i, p = len(df)-1, len(df)-2
    vals = [e9.iloc[i], e21.iloc[i], e50.iloc[i], rs.iloc[i], m.iloc[i], s.iloc[i]]
    if any(pd.isna(v) for v in vals):
        return None
    return {
        "price": float(close.iloc[i]),
        "ema9": float(e9.iloc[i]),
        "ema21": float(e21.iloc[i]),
        "ema50": float(e50.iloc[i]),
        "rsi": float(rs.iloc[i]),
        "macd": float(m.iloc[i]),
        "signal": float(s.iloc[i]),
        "hist": float(h.iloc[i]),
        "hist_prev": float(h.iloc[p]),
        "ema9_prev3": float(e9.iloc[max(0, i-3)]),
        "ema21_prev3": float(e21.iloc[max(0, i-3)]),
    }


def score_daily(x):
    score, reasons = 0, []
    if x["ema9"] > x["ema21"] > x["ema50"]:
        score += 15; reasons.append("Daily EMA 9 > 21 > 50")
    if x["ema9"] > x["ema9_prev3"] and x["ema21"] > x["ema21_prev3"]:
        score += 5; reasons.append("Daily EMA slopes rising")
    if x["macd"] > x["signal"] and x["hist"] >= x["hist_prev"]:
        score += 5; reasons.append("Daily MACD bullish")
    return score, reasons


def score_hourly(x):
    score, reasons = 0, []
    if x["ema9"] > x["ema21"] > x["ema50"]:
        score += 14; reasons.append("1H EMA alignment bullish")
    if 50 <= x["rsi"] <= 70:
        score += 5; reasons.append(f"1H RSI supportive ({x['rsi']:.1f})")
    if x["macd"] > x["signal"] and x["hist"] > x["hist_prev"]:
        score += 6; reasons.append("1H MACD strengthening")
    return score, reasons


def score_15m(x):
    score, reasons = 0, []
    if x["ema9"] > x["ema21"] > x["ema50"]:
        score += 12; reasons.append("15M EMA alignment bullish")
    if x["ema9"] > x["ema9_prev3"] and x["ema21"] > x["ema21_prev3"]:
        score += 5; reasons.append("15M EMA slopes rising")
    if 52 <= x["rsi"] <= 68:
        score += 6; reasons.append(f"15M RSI continuation zone ({x['rsi']:.1f})")
    if x["macd"] > x["signal"] and x["hist"] > x["hist_prev"]:
        score += 7; reasons.append("15M MACD strengthening")
    return score, reasons


def score_5m(x):
    score, reasons = 0, []
    if x["ema9"] > x["ema21"]:
        score += 7; reasons.append("5M EMA 9 above EMA 21")
    if x["price"] >= x["ema9"] and x["price"] <= x["ema9"] * 1.015:
        score += 5; reasons.append("5M price near EMA 9")
    if 50 <= x["rsi"] <= 67:
        score += 4; reasons.append(f"5M RSI supportive ({x['rsi']:.1f})")
    if x["macd"] > x["signal"] and x["hist"] > x["hist_prev"]:
        score += 4; reasons.append("5M MACD trigger bullish")
    return score, reasons


def analyze_symbol(symbol, min_price, max_price, min_dollar_volume):
    daily = get_bars(symbol, "1y", "1d")
    hourly = get_bars(symbol, "3mo", "1h")
    m15 = get_bars(symbol, "1mo", "15m")
    m5 = get_bars(symbol, "5d", "5m")

    d, h, f15, f5 = indicators(daily), indicators(hourly), indicators(m15), indicators(m5)
    if not all([d, h, f15, f5]):
        return None

    price = f5["price"]
    if not (min_price <= price <= max_price):
        return None

    avg_vol = float(daily["volume"].tail(20).mean())
    dollar_volume = price * avg_vol
    if dollar_volume < min_dollar_volume:
        return None

    ds, dr = score_daily(d)
    hs, hr = score_hourly(h)
    s15, r15 = score_15m(f15)
    s5, r5 = score_5m(f5)
    score = ds + hs + s15 + s5

    distance = (price / f15["ema21"] - 1) * 100
    penalties = []
    if distance > 4:
        score -= 12; penalties.append(f"Extended {distance:.1f}% above 15M EMA21")
    if f15["rsi"] > 75 or f5["rsi"] > 78:
        score -= 10; penalties.append("Intraday RSI overextended")
    if d["ema9"] <= d["ema21"] or h["ema9"] <= h["ema21"]:
        score -= 15; penalties.append("Higher-timeframe EMA conflict")

    score = max(0, min(100, score))
    prev_close = float(daily["close"].iloc[-2])
    day_change = (price / prev_close - 1) * 100

    if score >= 82 and s5 >= 15 and distance <= 3:
        status, grade = "READY — verify chart and risk", "A"
    elif score >= 72 and s5 < 15:
        status, grade = "WAIT — 5M entry incomplete", "B+"
    elif score >= 65:
        status, grade = "WATCH — developing", "B"
    elif distance > 4 or f15["rsi"] > 75:
        status, grade = "CAUTION — possibly chased", "C"
    else:
        status, grade = "SKIP", "D"

    return StockResult(
        symbol=symbol, status=status, grade=grade, score=score, price=price,
        day_change_pct=day_change, dollar_volume=dollar_volume,
        daily_trend=ds, hourly_confirmation=hs, setup_15m=s15, entry_5m=s5,
        rsi_15m=f15["rsi"], rsi_5m=f5["rsi"],
        distance_ema21_pct=distance,
        reasons="; ".join(dr + hr + r15 + r5 + penalties),
    )


def build_candidates(max_candidates: int, custom_symbols: Iterable[str] | None = None):
    symbols = []
    if custom_symbols:
        symbols.extend(str(x).strip().upper() for x in custom_symbols if str(x).strip())
    symbols.extend(DEFAULT_SYMBOLS)

    out, seen = [], set()
    for symbol in symbols:
        if symbol and symbol not in seen:
            seen.add(symbol)
            out.append(symbol)
        if len(out) >= max_candidates:
            break
    return out


def scan(max_candidates=30, custom_symbols=None, min_price=2.0, max_price=75.0,
         min_dollar_volume=10_000_000):
    rows = []
    for symbol in build_candidates(max_candidates, custom_symbols):
        try:
            result = analyze_symbol(symbol, min_price, max_price, min_dollar_volume)
            if result:
                rows.append(result.to_dict())
            time.sleep(0.1)
        except Exception as exc:
            print(f"Skipped {symbol}: {exc}")

    if not rows:
        return pd.DataFrame()
    return pd.DataFrame(rows).sort_values(
        ["score", "day_change_pct"], ascending=[False, False]
    ).reset_index(drop=True)
