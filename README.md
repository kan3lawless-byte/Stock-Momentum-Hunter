# Hunter Intelligence 4.0 Dashboard

This release adds a professional dashboard layer to the broad-market scanner.

## Added

- scan-stage summary cards,
- Top Hunter candidate cards,
- favorites during the current session,
- session scan history,
- downloadable scan-history CSV,
- options-oriented default filters,
- the existing broad U.S.-market two-stage scanner,
- Webull PaperTrade connection test,
- options budget and market-intelligence tabs.

## Upload to GitHub

Replace or add these files:

- `app.py`
- `scanner.py`
- `universe_builder.py`
- `intelligence.py`
- `risk_engine.py`
- `webull_connector.py`
- `requirements.txt`
- `README.md`

Do not upload Webull credentials or ZIP archives to GitHub.

## Recommended first scan

- All U.S.-listed stocks
- Include ETFs: On
- Minimum price: $10
- Maximum price: $500
- Minimum dollar volume: $20 million
- Minimum Hunter score: 75
- Fast filter: 500 symbols
- Deep scan: 30 candidates

Increase the universe gradually after confirming stable performance.

## Current limits

Buyer/seller analysis remains an OHLCV proxy. It is not yet true Webull Level 2 or time-and-sales data. Favorites and scan history are session-based. Live order submission remains locked.
