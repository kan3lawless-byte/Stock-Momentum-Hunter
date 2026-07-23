from __future__ import annotations

import os
from dataclasses import dataclass
from typing import Any

import streamlit as st


class WebullConfigurationError(RuntimeError):
    pass


class WebullConnectionError(RuntimeError):
    pass


@dataclass(frozen=True)
class WebullSettings:
    app_key: str
    app_secret: str
    environment: str = "paper"
    region_id: str = "us"
    live_trading_enabled: bool = False

    @property
    def endpoint(self) -> str:
        env = self.environment.strip().lower()
        if env in {"paper", "test", "sandbox", "uat"}:
            return "api.sandbox.webull.com"
        if env in {"prod", "production", "live"}:
            return "api.webull.com"
        raise WebullConfigurationError(
            "WEBULL_ENVIRONMENT must be paper/test/sandbox/uat or prod/production/live."
        )


def _read_setting(name: str, default: Any = None) -> Any:
    try:
        if name in st.secrets:
            return st.secrets[name]
    except Exception:
        pass
    return os.getenv(name, default)


def _as_bool(value: Any) -> bool:
    if isinstance(value, bool):
        return value
    return str(value).strip().lower() in {"1", "true", "yes", "on"}


def load_settings() -> WebullSettings:
    app_key = str(_read_setting("WEBULL_APP_KEY", "")).strip()
    app_secret = str(_read_setting("WEBULL_APP_SECRET", "")).strip()
    environment = str(_read_setting("WEBULL_ENVIRONMENT", "paper")).strip()
    region_id = str(_read_setting("WEBULL_REGION_ID", "us")).strip()
    live_enabled = _as_bool(_read_setting("WEBULL_LIVE_TRADING_ENABLED", False))

    if not app_key or not app_secret:
        raise WebullConfigurationError("Missing WEBULL_APP_KEY or WEBULL_APP_SECRET.")
    if live_enabled:
        raise WebullConfigurationError(
            "WEBULL_LIVE_TRADING_ENABLED must remain false in this release."
        )

    return WebullSettings(
        app_key=app_key,
        app_secret=app_secret,
        environment=environment,
        region_id=region_id,
        live_trading_enabled=False,
    )


def credentials_status() -> dict[str, Any]:
    app_key = str(_read_setting("WEBULL_APP_KEY", "")).strip()
    app_secret = str(_read_setting("WEBULL_APP_SECRET", "")).strip()
    environment = str(_read_setting("WEBULL_ENVIRONMENT", "paper")).strip()
    return {
        "app_key": bool(app_key),
        "app_secret": bool(app_secret),
        "environment": environment,
        "ready": bool(app_key and app_secret),
    }


def _extract_json(response: Any) -> Any:
    status_code = getattr(response, "status_code", None)
    try:
        payload = response.json()
    except Exception as exc:
        text = getattr(response, "text", "")
        raise WebullConnectionError(
            f"Webull returned a non-JSON response"
            f"{f' (HTTP {status_code})' if status_code else ''}: {text}"
        ) from exc

    if status_code is not None and status_code != 200:
        raise WebullConnectionError(
            f"Webull connection failed with HTTP {status_code}: {payload}"
        )
    return payload


def _normalize_accounts(payload: Any) -> list[dict[str, Any]]:
    if isinstance(payload, list):
        return [item for item in payload if isinstance(item, dict)]
    if not isinstance(payload, dict):
        return []
    for key in ("data", "accounts", "account_list", "result"):
        value = payload.get(key)
        if isinstance(value, list):
            return [item for item in value if isinstance(item, dict)]
        if isinstance(value, dict):
            for nested_key in ("accounts", "account_list", "items"):
                nested = value.get(nested_key)
                if isinstance(nested, list):
                    return [item for item in nested if isinstance(item, dict)]
    return [payload] if payload else []


def test_webull_connection() -> dict[str, Any]:
    settings = load_settings()
    try:
        from webull.core.client import ApiClient
        from webull.trade.trade_client import TradeClient
    except ImportError as exc:
        raise WebullConfigurationError(
            "The Webull SDK is not installed. Confirm that "
            "webull-openapi-python-sdk is in requirements.txt and reboot the app."
        ) from exc

    try:
        api_client = ApiClient(
            settings.app_key,
            settings.app_secret,
            settings.region_id,
        )
        api_client.add_endpoint(settings.region_id, settings.endpoint)
        trade_client = TradeClient(api_client)
        response = trade_client.account_v2.get_account_list()
        payload = _extract_json(response)
        return {
            "ok": True,
            "endpoint": settings.endpoint,
            "environment": settings.environment,
            "accounts": _normalize_accounts(payload),
        }
    except (WebullConfigurationError, WebullConnectionError):
        raise
    except Exception as exc:
        raise WebullConnectionError(
            "Webull could not complete the connection test. On the first attempt, "
            "open the Webull mobile app and approve any token verification request, "
            f"then try again. Technical detail: {exc}"
        ) from exc
