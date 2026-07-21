# Stock Momentum Hunter

A Streamlit stock scanner for **long setups only**.

It ranks liquid U.S. equities using:

- Daily trend: EMA 9 / 21 / 50 and MACD
- 1-hour confirmation
- 15-minute setup
- 5-minute entry
- RSI and MACD alignment
- Liquidity, price, and anti-chasing filters
- READY / WAIT / WATCH / CAUTION / SKIP labels

## Important limitation

No indicator can guarantee that a stock will rise today. The app is a screening
tool designed to reduce a large market to a smaller review list.

## Data source

The app uses Alpaca's stock market-data and assets APIs. Create an Alpaca account
and obtain API credentials.

The free IEX feed represents IEX data rather than every U.S. exchange. Depending
on your Alpaca plan, `delayed_sip` or `sip` may provide broader consolidated data.

## Streamlit Community Cloud setup

Create a new GitHub repository and upload:

- `app.py`
- `scanner.py`
- `requirements.txt`

Deploy `app.py` in Streamlit Community Cloud.

Then open:

**Manage app → Settings → Secrets**

Add:

```toml
ALPACA_API_KEY = "your_key"
ALPACA_SECRET_KEY = "your_secret"
```

Never place API keys directly inside a public GitHub file.

## Suggested repository name

`Stock-Momentum-Hunter`

## Webull

The scanner covers tradable U.S. equities available from the selected data
source. Before trading, confirm that the ticker is supported in your Webull
account and review the live Webull quote, spread, chart, and order conditions.
