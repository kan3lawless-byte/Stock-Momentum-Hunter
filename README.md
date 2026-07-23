# Stock Momentum Options Hunter — Webull Paper Connection

Upload these files to the GitHub repository:

- `app.py`
- `scanner.py`
- `webull_connector.py`
- `requirements.txt`
- `README.md`

Do not upload your Webull keys to GitHub.

## Streamlit Secrets

```toml
WEBULL_APP_KEY = "YOUR_REAL_APP_KEY"
WEBULL_APP_SECRET = "YOUR_REAL_APP_SECRET"
WEBULL_ENVIRONMENT = "paper"
WEBULL_REGION_ID = "us"
WEBULL_LIVE_TRADING_ENABLED = false
```

Save the secrets and reboot the app.

## Test

1. Open the deployed app.
2. Select **Webull Connection**.
3. Confirm both credentials show **Detected**.
4. Click **Test Webull Paper Connection**.
5. Check the Webull mobile app for a verification request.
6. Approve it and wait for the account response.

This release does not submit, modify, or cancel orders.
