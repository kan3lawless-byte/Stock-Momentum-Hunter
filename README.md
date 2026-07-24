# Hunter Intelligence — Webull Phase 2

This release expands Stock Momentum Hunter into a modular foundation:

- multi-timeframe stock scanner,
- market-participation proxy,
- budget-aware options risk planning,
- secure Webull PaperTrade account connection test.

## GitHub files

Upload or replace:

- `app.py`
- `scanner.py`
- `webull_connector.py`
- `intelligence.py`
- `risk_engine.py`
- `requirements.txt`
- `README.md`

Never commit Webull credentials.

## Streamlit Secrets

```toml
WEBULL_APP_KEY = "YOUR_KEY"
WEBULL_APP_SECRET = "YOUR_SECRET"
WEBULL_ENVIRONMENT = "paper"
WEBULL_REGION_ID = "us"
WEBULL_LIVE_TRADING_ENABLED = false
```

## Test sequence

1. Commit the files to GitHub.
2. Wait for Streamlit to rebuild.
3. Open the **Webull** tab.
4. Confirm the key and secret show **Detected**.
5. Click **Test Webull Paper Connection**.
6. Confirm Webull returns an authorized account.

## Important data distinction

The Market Intelligence tab currently uses an OHLCV candle-based pressure proxy.
It is not Level 2, tick, footprint, or time-and-sales data. Those Webull sources will
be enabled only after the account connection and the required OpenAPI market-data
subscriptions are confirmed.

## Safety

This release contains no function that places, modifies, or cancels an order.
Live trading remains locked.
