"""
Concrete market-data provider adapters.

Alpha Vantage (free tier, API key required, ~5-25 requests/day-minute
depending on current plan — see README) covers spot FX rates including
XAU/USD, XAG/USD and major FX pairs.

FRED (Federal Reserve Economic Data, free API key) is used for series
that Alpha Vantage's free tier doesn't cover well, such as US10Y
treasury yield and crude oil, and is generally end-of-day rather than
intraday — intraday % changes for FRED-backed series will often show
N/A between daily updates, which is expected and disclosed in the GUI.
"""
from __future__ import annotations

from abc import ABC, abstractmethod
from datetime import datetime, timezone
from typing import Optional

from app.config.settings import secrets
from app.utils.http_client import http_client, HttpError
from app.utils.logger import get_logger

logger = get_logger(__name__)


class PriceProvider(ABC):
    name: str = "base"

    @abstractmethod
    async def get_price(self, symbol_config: dict) -> Optional[float]:
        """Return the latest price for the given symbol config, or None
        if unavailable. Must not raise for ordinary "no data" cases."""
        raise NotImplementedError

    def is_available(self) -> bool:
        return True


class AlphaVantageProvider(PriceProvider):
    name = "alphavantage"
    BASE_URL = "https://www.alphavantage.co/query"

    def is_available(self) -> bool:
        return bool(secrets.alphavantage_key)

    async def get_price(self, symbol_config: dict) -> Optional[float]:
        if not self.is_available():
            return None

        kind = symbol_config["av_kind"]  # "fx" or "quote"
        try:
            if kind == "fx":
                params = {
                    "function": "CURRENCY_EXCHANGE_RATE",
                    "from_currency": symbol_config["from_currency"],
                    "to_currency": symbol_config["to_currency"],
                    "apikey": secrets.alphavantage_key,
                }
                data = await http_client.get_json(self.BASE_URL, params=params)
                rate = (data or {}).get("Realtime Currency Exchange Rate", {}).get("5. Exchange Rate")
                return float(rate) if rate is not None else None

            elif kind == "quote":
                params = {
                    "function": "GLOBAL_QUOTE",
                    "symbol": symbol_config["av_symbol"],
                    "apikey": secrets.alphavantage_key,
                }
                data = await http_client.get_json(self.BASE_URL, params=params)
                price = (data or {}).get("Global Quote", {}).get("05. price")
                return float(price) if price is not None else None

            logger.warning("Unknown Alpha Vantage kind: %s", kind)
            return None

        except (HttpError, TypeError, ValueError) as exc:
            logger.warning("[alphavantage] failed to fetch %s: %s", symbol_config.get("symbol"), exc)
            return None


class FredProvider(PriceProvider):
    name = "fred"
    BASE_URL = "https://api.stlouisfed.org/fred/series/observations"

    def is_available(self) -> bool:
        return bool(secrets.fred_api_key)

    async def get_price(self, symbol_config: dict) -> Optional[float]:
        if not self.is_available():
            return None
        series_id = symbol_config.get("fred_series_id")
        if not series_id:
            return None

        params = {
            "series_id": series_id,
            "api_key": secrets.fred_api_key,
            "file_type": "json",
            "sort_order": "desc",
            "limit": "5",
        }
        try:
            data = await http_client.get_json(self.BASE_URL, params=params)
            observations = (data or {}).get("observations", [])
            for obs in observations:
                value = obs.get("value")
                if value not in (None, ".", ""):
                    return float(value)
            return None
        except (HttpError, TypeError, ValueError) as exc:
            logger.warning("[fred] failed to fetch %s: %s", series_id, exc)
            return None
