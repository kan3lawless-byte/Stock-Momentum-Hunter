# Hunter Intelligence 3.0 — Broad-Market Scanner

This update removes the old 60-symbol ceiling.

## New scanning architecture

Hunter now uses two stages:

1. **Fast market filter** — daily price, liquidity, EMA trend, RSI, MACD, and
   20-day momentum across a large U.S.-listed universe.
2. **Deep scan** — Daily, 1H, 15M, and 5M analysis only for the strongest
   fast-filter candidates.

The app can start with up to 8,000 symbols, subject to available symbols,
Yahoo Finance responses, hosting resources, and data-provider limits.

## Files to upload to GitHub

Upload or replace:

- `app.py`
- `scanner.py`
- `universe_builder.py`
- `intelligence.py`
- `risk_engine.py`
- `webull_connector.py`
- `requirements.txt`
- `README.md`

Never upload Webull credentials to GitHub.

## Streamlit Secrets

```toml
WEBULL_APP_KEY = "YOUR_REAL_APP_KEY"
WEBULL_APP_SECRET = "YOUR_REAL_APP_SECRET"
WEBULL_ENVIRONMENT = "paper"
WEBULL_REGION_ID = "us"
WEBULL_LIVE_TRADING_ENABLED = false
```

## Universe source

The broad-market mode downloads Nasdaq Trader's Nasdaq-listed and other-listed
symbol directories. It removes test issues, duplicates, and ETFs unless the
ETF toggle is enabled.

This is a broad U.S.-listed-market proxy. It is not yet an exact list of every
security enabled for trading or options in the user's Webull account.

## Recommended first test

Start with:

- Universe: All U.S.-listed stocks
- Fast-filter symbols: 500
- Deep-scan candidates: 30
- Minimum dollar volume: $10 million

After that works reliably, increase the fast-filter universe to 1,000, 2,000,
or more. A full 8,000-symbol scan can be slow on Streamlit Community Cloud and
may encounter temporary data-provider throttling.

## Safety

This release does not submit, modify, or cancel orders. Live trading remains
locked.
