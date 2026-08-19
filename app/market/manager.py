"""
MarketDataManager: polls configured providers for each tracked asset,
keeps an in-memory rolling history per symbol, and computes % change
over 1m / 5m / 15m / 1h / 1d windows purely from *observed* price
points. If there isn't yet a price point old enough to cover a given
window, that change is left as None so the GUI shows "N/A" — changes
are never estimated or interpolated.

History is kept in memory (bounded deque) rather than SQLite: it is
inherently ephemeral/derived data, rebuilt naturally as the app runs,
and avoids unnecessary disk I/O on a fast poll cycle.
"""
from __future__ import annotations

from collections import deque
from datetime import datetime, timedelta, timezone
from typing import Deque, Dict, List, Optional

from app.market.assets import TRACKED_ASSETS
from app.market.base import MarketQuote, PricePoint
from app.market.providers import AlphaVantageProvider, FredProvider
from app.utils.logger import get_logger

logger = get_logger(__name__)

MAX_HISTORY_PER_SYMBOL = 2000

WINDOWS = {
    "change_1m": timedelta(minutes=1),
    "change_5m": timedelta(minutes=5),
    "change_15m": timedelta(minutes=15),
    "change_1h": timedelta(hours=1),
    "change_1d": timedelta(days=1),
}


class MarketDataManager:
    def __init__(self) -> None:
        self._providers = {
            "alphavantage": AlphaVantageProvider(),
            "fred": FredProvider(),
        }
        self._history: Dict[str, Deque[PricePoint]] = {
            asset["symbol"]: deque(maxlen=MAX_HISTORY_PER_SYMBOL) for asset in TRACKED_ASSETS
        }
        self._last_error: Dict[str, str] = {}

    async def refresh_all(self) -> Dict[str, MarketQuote]:
        quotes: Dict[str, MarketQuote] = {}
        for asset in TRACKED_ASSETS:
            quotes[asset["symbol"]] = await self._refresh_one(asset)
        return quotes

    async def _refresh_one(self, asset: dict) -> MarketQuote:
        symbol = asset["symbol"]
        provider_name = asset["provider"]
        provider = self._providers.get(provider_name)

        if provider is None or not provider.is_available():
            return MarketQuote(
                symbol=symbol,
                display_name=asset["display_name"],
                price=None,
                updated_at=None,
                error=f"Provider '{provider_name}' not configured (missing API key).",
            )

        price = await provider.get_price(asset)
        now = datetime.now(timezone.utc)

        if price is None:
            self._last_error[symbol] = "No data returned from provider."
            return self._build_quote(asset, current_price=None, now=now)

        self._history[symbol].append(PricePoint(symbol=symbol, price=price, timestamp=now))
        self._last_error.pop(symbol, None)
        return self._build_quote(asset, current_price=price, now=now)

    def _build_quote(self, asset: dict, current_price: Optional[float], now: datetime) -> MarketQuote:
        symbol = asset["symbol"]
        history = self._history[symbol]

        if current_price is None:
            if history:
                last = history[-1]
                return MarketQuote(
                    symbol=symbol,
                    display_name=asset["display_name"],
                    price=last.price,
                    updated_at=last.timestamp,
                    error=self._last_error.get(symbol, "Stale: latest refresh failed."),
                    **self._compute_changes(history, last.price, last.timestamp),
                )
            return MarketQuote(
                symbol=symbol,
                display_name=asset["display_name"],
                price=None,
                updated_at=None,
                error=self._last_error.get(symbol, "No data available yet."),
            )

        changes = self._compute_changes(history, current_price, now)
        return MarketQuote(
            symbol=symbol,
            display_name=asset["display_name"],
            price=current_price,
            updated_at=now,
            **changes,
        )

    @staticmethod
    def _compute_changes(history: Deque[PricePoint], current_price: float, now: datetime) -> dict:
        result: Dict[str, Optional[float]] = {key: None for key in WINDOWS}
        points: List[PricePoint] = list(history)

        for key, window in WINDOWS.items():
            target_time = now - window
            # Find the point closest to (but not after) target_time.
            candidate: Optional[PricePoint] = None
            for point in points:
                if point.timestamp <= target_time:
                    if candidate is None or point.timestamp > candidate.timestamp:
                        candidate = point
            if candidate is not None and candidate.price:
                pct = (current_price - candidate.price) / candidate.price * 100
                result[key] = round(pct, 3)
        return result


market_data_manager = MarketDataManager()
