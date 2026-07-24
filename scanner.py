from __future__ import annotations

import time
from dataclasses import asdict, dataclass
from typing import Any, Callable, Iterable

import numpy as np
import pandas as pd
import yfinance as yf

from universe_builder import FALLBACK_SYMBOLS, get_universe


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
    df = df.rename(
        columns={c: str(c).lower().replace(" ", "_") for c in df.columns}
    )
    needed = ["open", "high", "low", "close", "volume"]
    if any(c not in df.columns for c in needed):
        return pd.DataFrame()
    for column in needed:
        df[column] = pd.to_numeric(df[column], errors="coerce")
    return df.dropna(subset=needed).sort_index().reset_index(drop=False)


def get_bars(symbol: str, period: str, interval: str) -> pd.DataFrame:
    try:
        return clean(
            yf.download(
                symbol,
                period=period,
                interval=interval,
                auto_adjust=True,
                progress=False,
                threads=False,
                prepost=False,
                timeout=20,
            )
        )
    except Exception:
        return pd.DataFrame()


def indicators(df: pd.DataFrame):
    if len(df) < 55:
        return None
    close = df["close"]
    e9, e21, e50 = ema(close, 9), ema(close, 21), ema(close, 50)
    rs = rsi(close)
    m, s, h = macd(close)
    i, p = len(df) - 1, len(df) - 2
    vals = [e9.iloc[i], e21.iloc[i], e50.iloc[i], rs.iloc[i], m.iloc[i], s.iloc[i]]
    if any(pd.isna(value) for value in vals):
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
        "ema9_prev3": float(e9.iloc[max(0, i - 3)]),
        "ema21_prev3": float(e21.iloc[max(0, i - 3)]),
    }


def score_daily(x):
    score, reasons = 0, []
    if x["ema9"] > x["ema21"] > x["ema50"]:
        score += 15
        reasons.append("Daily EMA 9 > 21 > 50")
    if x["ema9"] > x["ema9_prev3"] and x["ema21"] > x["ema21_prev3"]:
        score += 5
        reasons.append("Daily EMA slopes rising")
    if x["macd"] > x["signal"] and x["hist"] >= x["hist_prev"]:
        score += 5
        reasons.append("Daily MACD bullish")
    return score, reasons


def score_hourly(x):
    score, reasons = 0, []
    if x["ema9"] > x["ema21"] > x["ema50"]:
        score += 14
        reasons.append("1H EMA alignment bullish")
    if 50 <= x["rsi"] <= 70:
        score += 5
        reasons.append(f"1H RSI supportive ({x['rsi']:.1f})")
    if x["macd"] > x["signal"] and x["hist"] > x["hist_prev"]:
        score += 6
        reasons.append("1H MACD strengthening")
    return score, reasons


def score_15m(x):
    score, reasons = 0, []
    if x["ema9"] > x["ema21"] > x["ema50"]:
        score += 12
        reasons.append("15M EMA alignment bullish")
    if x["ema9"] > x["ema9_prev3"] and x["ema21"] > x["ema21_prev3"]:
        score += 5
        reasons.append("15M EMA slopes rising")
    if 52 <= x["rsi"] <= 68:
        score += 6
        reasons.append(f"15M RSI continuation zone ({x['rsi']:.1f})")
    if x["macd"] > x["signal"] and x["hist"] > x["hist_prev"]:
        score += 7
        reasons.append("15M MACD strengthening")
    return score, reasons


def score_5m(x):
    score, reasons = 0, []
    if x["ema9"] > x["ema21"]:
        score += 7
        reasons.append("5M EMA 9 above EMA 21")
    if x["price"] >= x["ema9"] and x["price"] <= x["ema9"] * 1.015:
        score += 5
        reasons.append("5M price near EMA 9")
    if 50 <= x["rsi"] <= 67:
        score += 4
        reasons.append(f"5M RSI supportive ({x['rsi']:.1f})")
    if x["macd"] > x["signal"] and x["hist"] > x["hist_prev"]:
        score += 4
        reasons.append("5M MACD trigger bullish")
    return score, reasons


def analyze_symbol(symbol, min_price, max_price, min_dollar_volume):
    daily = get_bars(symbol, "1y", "1d")
    hourly = get_bars(symbol, "3mo", "1h")
    m15 = get_bars(symbol, "1mo", "15m")
    m5 = get_bars(symbol, "5d", "5m")

    d, h, f15, f5 = (
        indicators(daily),
        indicators(hourly),
        indicators(m15),
        indicators(m5),
    )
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
        score -= 12
        penalties.append(f"Extended {distance:.1f}% above 15M EMA21")
    if f15["rsi"] > 75 or f5["rsi"] > 78:
        score -= 10
        penalties.append("Intraday RSI overextended")
    if d["ema9"] <= d["ema21"] or h["ema9"] <= h["ema21"]:
        score -= 15
        penalties.append("Higher-timeframe EMA conflict")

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
        symbol=symbol,
        status=status,
        grade=grade,
        score=score,
        price=price,
        day_change_pct=day_change,
        dollar_volume=dollar_volume,
        daily_trend=ds,
        hourly_confirmation=hs,
        setup_15m=s15,
        entry_5m=s5,
        rsi_15m=f15["rsi"],
        rsi_5m=f5["rsi"],
        distance_ema21_pct=distance,
        reasons="; ".join(dr + hr + r15 + r5 + penalties),
    )


def _prefilter_batch(
    symbols: list[str],
    min_price: float,
    max_price: float,
    min_dollar_volume: float,
) -> list[dict[str, float | str]]:
    try:
        raw = yf.download(
            tickers=symbols,
            period="6mo",
            interval="1d",
            auto_adjust=True,
            progress=False,
            threads=True,
            group_by="ticker",
            timeout=30,
        )
    except Exception:
        return []

    rows = []
    for symbol in symbols:
        try:
            if isinstance(raw.columns, pd.MultiIndex):
                if symbol not in raw.columns.get_level_values(0):
                    continue
                frame = raw[symbol].dropna(how="all")
            else:
                if len(symbols) != 1:
                    continue
                frame = raw.dropna(how="all")

            if frame.empty or len(frame) < 55:
                continue
            close = pd.to_numeric(frame["Close"], errors="coerce").dropna()
            volume = pd.to_numeric(frame["Volume"], errors="coerce").dropna()
            if len(close) < 55 or len(volume) < 20:
                continue

            price = float(close.iloc[-1])
            avg_volume = float(volume.tail(20).mean())
            dollar_volume = price * avg_volume
            if not (min_price <= price <= max_price):
                continue
            if dollar_volume < min_dollar_volume:
                continue

            e9, e21, e50 = ema(close, 9), ema(close, 21), ema(close, 50)
            rs = rsi(close)
            m, s, h = macd(close)
            i = len(close) - 1
            daily_score = 0
            if e9.iloc[i] > e21.iloc[i] > e50.iloc[i]:
                daily_score += 45
            if e9.iloc[i] > e9.iloc[max(0, i - 5)]:
                daily_score += 15
            if e21.iloc[i] > e21.iloc[max(0, i - 5)]:
                daily_score += 10
            if m.iloc[i] > s.iloc[i]:
                daily_score += 15
            if 45 <= rs.iloc[i] <= 72:
                daily_score += 10
            change20 = (price / float(close.iloc[-21]) - 1) * 100
            daily_score += max(-5, min(5, change20 / 4))

            rows.append(
                {
                    "symbol": symbol,
                    "prefilter_score": float(daily_score),
                    "price": price,
                    "dollar_volume": dollar_volume,
                    "change_20d_pct": float(change20),
                }
            )
        except Exception:
            continue
    return rows


def fast_prefilter(
    symbols: list[str],
    min_price: float,
    max_price: float,
    min_dollar_volume: float,
    universe_limit: int,
    deep_scan_limit: int,
    progress_callback: Callable[[float, str], None] | None = None,
) -> pd.DataFrame:
    limited = symbols[:universe_limit]
    batch_size = 100
    rows: list[dict[str, float | str]] = []

    for start in range(0, len(limited), batch_size):
        batch = limited[start : start + batch_size]
        rows.extend(
            _prefilter_batch(batch, min_price, max_price, min_dollar_volume)
        )
        if progress_callback:
            completed = min(start + len(batch), len(limited))
            progress_callback(
                completed / max(1, len(limited)) * 0.55,
                f"Fast filter: {completed:,}/{len(limited):,} symbols",
            )
        time.sleep(0.15)

    if not rows:
        return pd.DataFrame()

    frame = pd.DataFrame(rows)
    frame = frame.sort_values(
        ["prefilter_score", "dollar_volume"],
        ascending=[False, False],
    )
    return frame.head(deep_scan_limit).reset_index(drop=True)


def scan_market(
    universe_mode: str = "Quick liquid list",
    custom_symbols: Iterable[str] | None = None,
    include_etfs: bool = False,
    universe_limit: int = 500,
    deep_scan_limit: int = 60,
    min_price: float = 2.0,
    max_price: float = 75.0,
    min_dollar_volume: float = 10_000_000,
    progress_callback: Callable[[float, str], None] | None = None,
) -> tuple[pd.DataFrame, dict[str, Any]]:
    symbols, metadata = get_universe(
        universe_mode,
        custom_symbols=custom_symbols,
        include_etfs=include_etfs,
    )
    if not symbols:
        return pd.DataFrame(), {**metadata, "error": "No symbols selected."}

    prefiltered = fast_prefilter(
        symbols=symbols,
        min_price=min_price,
        max_price=max_price,
        min_dollar_volume=min_dollar_volume,
        universe_limit=min(universe_limit, len(symbols)),
        deep_scan_limit=deep_scan_limit,
        progress_callback=progress_callback,
    )

    deep_symbols = (
        prefiltered["symbol"].tolist()
        if not prefiltered.empty
        else list(symbols[:deep_scan_limit])
    )

    rows = []
    for index, symbol in enumerate(deep_symbols, start=1):
        try:
            result = analyze_symbol(
                symbol, min_price, max_price, min_dollar_volume
            )
            if result:
                row = result.to_dict()
                match = prefiltered[prefiltered["symbol"] == symbol]
                row["prefilter_score"] = (
                    float(match.iloc[0]["prefilter_score"])
                    if not match.empty
                    else np.nan
                )
                rows.append(row)
        except Exception as exc:
            print(f"Skipped {symbol}: {exc}")

        if progress_callback:
            progress_callback(
                0.55 + 0.45 * index / max(1, len(deep_symbols)),
                f"Deep scan: {index}/{len(deep_symbols)} candidates",
            )
        time.sleep(0.08)

    result_frame = (
        pd.DataFrame(rows).sort_values(
            ["score", "day_change_pct"], ascending=[False, False]
        ).reset_index(drop=True)
        if rows
        else pd.DataFrame()
    )
    stats = {
        **metadata,
        "requested_universe_limit": universe_limit,
        "symbols_fast_filtered": min(universe_limit, len(symbols)),
        "passed_fast_filter": len(prefiltered),
        "deep_scanned": len(deep_symbols),
        "qualified_results": len(result_frame),
    }
    return result_frame, stats


# Backward-compatible function used by earlier releases.
def scan(
    max_candidates=30,
    custom_symbols=None,
    min_price=2.0,
    max_price=75.0,
    min_dollar_volume=10_000_000,
):
    return scan_market(
        universe_mode="Quick liquid list",
        custom_symbols=custom_symbols,
        universe_limit=max_candidates,
        deep_scan_limit=max_candidates,
        min_price=min_price,
        max_price=max_price,
        min_dollar_volume=min_dollar_volume,
    )[0]
