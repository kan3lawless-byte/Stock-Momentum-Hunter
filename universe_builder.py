from __future__ import annotations

from io import StringIO
from typing import Iterable

import pandas as pd
import requests

NASDAQ_LISTED_URL = "https://www.nasdaqtrader.com/dynamic/SymDir/nasdaqlisted.txt"
OTHER_LISTED_URL = "https://www.nasdaqtrader.com/dynamic/SymDir/otherlisted.txt"

FALLBACK_SYMBOLS = [
    "AAPL", "AMD", "AMZN", "AVGO", "BAC", "COIN", "F", "GOOGL", "HOOD",
    "INTC", "META", "MSFT", "MU", "NFLX", "NVDA", "PLTR", "RIVN", "SOFI",
    "TSLA", "UBER", "MARA", "RIOT", "SNAP", "NIO", "LCID", "DKNG", "SHOP",
    "PYPL", "ROKU", "SQ", "ARM", "SMCI", "XOM", "CVX", "JPM", "WFC",
    "PFE", "MRNA", "GME", "AMC", "RDDT", "CRWD", "NET", "ORCL", "QCOM",
    "DIS", "WMT", "COST", "BA", "DAL", "AAL", "CCL", "RBLX", "UPST",
    "AFRM", "PATH", "AI", "IONQ", "QBTS", "SOUN", "BBAI",
]


def _download_pipe_file(url: str) -> pd.DataFrame:
    response = requests.get(
        url,
        timeout=20,
        headers={"User-Agent": "Hunter-Intelligence/3.0"},
    )
    response.raise_for_status()
    frame = pd.read_csv(StringIO(response.text), sep="|")
    frame = frame.loc[
        ~frame.iloc[:, 0].astype(str).str.contains("File Creation Time", na=False)
    ].copy()
    return frame


def _normalize_symbol(symbol: str) -> str:
    # Yahoo Finance uses a dash for share classes such as BRK.B -> BRK-B.
    return str(symbol).strip().upper().replace(".", "-")


def load_us_listed_universe(
    include_etfs: bool = False,
    include_test_issues: bool = False,
) -> pd.DataFrame:
    """
    Build a broad U.S.-listed stock universe from Nasdaq Trader symbol files.

    This is a U.S.-listed-market proxy, not a guarantee that every symbol is
    enabled for trading or options inside a particular Webull account.
    """
    frames: list[pd.DataFrame] = []

    nasdaq = _download_pipe_file(NASDAQ_LISTED_URL)
    if "Symbol" in nasdaq.columns:
        q = nasdaq.copy()
        q["exchange"] = "NASDAQ"
        q["security_name"] = q.get("Security Name", "")
        q["test_issue"] = q.get("Test Issue", "N")
        q["is_etf"] = q.get("ETF", "N")
        q["symbol"] = q["Symbol"].map(_normalize_symbol)
        frames.append(q[["symbol", "security_name", "exchange", "test_issue", "is_etf"]])

    other = _download_pipe_file(OTHER_LISTED_URL)
    if "ACT Symbol" in other.columns:
        exchange_map = {
            "A": "NYSE American",
            "N": "NYSE",
            "P": "NYSE Arca",
            "Z": "Cboe BZX",
            "V": "IEX",
        }
        q = other.copy()
        q["exchange"] = q.get("Exchange", "").map(exchange_map).fillna(
            q.get("Exchange", "")
        )
        q["security_name"] = q.get("Security Name", "")
        q["test_issue"] = q.get("Test Issue", "N")
        q["is_etf"] = q.get("ETF", "N")
        q["symbol"] = q["ACT Symbol"].map(_normalize_symbol)
        frames.append(q[["symbol", "security_name", "exchange", "test_issue", "is_etf"]])

    if not frames:
        raise RuntimeError("The U.S. symbol directory returned no usable records.")

    universe = pd.concat(frames, ignore_index=True)
    universe = universe.dropna(subset=["symbol"])
    universe = universe[universe["symbol"].str.match(r"^[A-Z0-9-]+$", na=False)]

    if not include_test_issues:
        universe = universe[universe["test_issue"].fillna("N") != "Y"]
    if not include_etfs:
        universe = universe[universe["is_etf"].fillna("N") != "Y"]

    universe = universe.drop_duplicates("symbol").sort_values("symbol")
    return universe.reset_index(drop=True)


def get_universe(
    mode: str,
    custom_symbols: Iterable[str] | None = None,
    include_etfs: bool = False,
) -> tuple[list[str], dict]:
    custom = [
        _normalize_symbol(item)
        for item in (custom_symbols or [])
        if str(item).strip()
    ]

    if mode == "Custom watchlist":
        symbols = list(dict.fromkeys(custom))
        return symbols, {
            "source": "Custom watchlist",
            "listed_count": len(symbols),
            "fallback_used": False,
        }

    if mode == "Quick liquid list":
        symbols = list(dict.fromkeys(custom + FALLBACK_SYMBOLS))
        return symbols, {
            "source": "Built-in liquid list",
            "listed_count": len(symbols),
            "fallback_used": False,
        }

    try:
        frame = load_us_listed_universe(include_etfs=include_etfs)
        symbols = list(dict.fromkeys(custom + frame["symbol"].tolist()))
        return symbols, {
            "source": "Nasdaq Trader U.S. listed symbol directory",
            "listed_count": len(symbols),
            "fallback_used": False,
        }
    except Exception as exc:
        symbols = list(dict.fromkeys(custom + FALLBACK_SYMBOLS))
        return symbols, {
            "source": "Built-in fallback list",
            "listed_count": len(symbols),
            "fallback_used": True,
            "warning": str(exc),
        }
