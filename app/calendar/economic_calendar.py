"""
Economic calendar module.

There is no single universally-free, high-quality economic-calendar API.
To respect the "no paywall bypassing, no hardcoded keys, configurable
provider" requirement, this module defines a small provider interface
and ships two adapters:

  - FredReleaseCalendarProvider: uses FRED's free "releases" endpoints
    to list upcoming/recent U.S. macro data releases (CPI, NFP, GDP,
    retail sales, etc.). Free, requires only a FRED API key. Coverage
    is U.S.-only and less rich than commercial calendars (no consensus
    forecast figures), which is disclosed in the GUI.
  - TradingEconomicsProvider: adapter stub for TradingEconomics' API,
    which has a paid tier and a very limited free/guest tier. Only
    activates if TRADINGECONOMICS_KEY is set; otherwise cleanly
    reports itself unavailable rather than being used.

Users can pick the active provider in Settings; both degrade gracefully
if unconfigured, and the calendar tab simply shows "no data" rather
than fabricated events.
"""
from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import List, Optional

from app.config.settings import secrets
from app.utils.http_client import http_client, HttpError
from app.utils.logger import get_logger

logger = get_logger(__name__)


@dataclass
class CalendarEvent:
    name: str
    country: str
    date: datetime
    source: str
    importance: str = "MEDIUM"  # provider-reported or heuristic; see notes below
    note: str = ""


class CalendarProvider(ABC):
    name: str = "base"

    @abstractmethod
    async def get_events(self, days_ahead: int = 14, days_back: int = 3) -> List[CalendarEvent]:
        raise NotImplementedError

    def is_available(self) -> bool:
        return True


# Release IDs for the U.S. macro series most relevant to XAUUSD, per FRED's
# public release catalog (https://fred.stlouisfed.org/releases).
KEY_FRED_RELEASES = {
    "10": "Consumer Price Index (CPI)",
    "46": "PPI (Producer Price Index)",
    "50": "Employment Situation (NFP / Unemployment Rate)",
    "53": "GDP",
    "58": "Retail Sales",
    "20": "H.15 Selected Interest Rates",
    "175": "FOMC statements/minutes (via press releases)",
}


class FredReleaseCalendarProvider(CalendarProvider):
    name = "fred"
    BASE_URL = "https://api.stlouisfed.org/fred/release/dates"

    def is_available(self) -> bool:
        return bool(secrets.fred_api_key)

    async def get_events(self, days_ahead: int = 14, days_back: int = 3) -> List[CalendarEvent]:
        if not self.is_available():
            return []

        now = datetime.now(timezone.utc)
        start = (now - timedelta(days=days_back)).strftime("%Y-%m-%d")
        end = (now + timedelta(days=days_ahead)).strftime("%Y-%m-%d")

        events: List[CalendarEvent] = []
        for release_id, label in KEY_FRED_RELEASES.items():
            params = {
                "release_id": release_id,
                "api_key": secrets.fred_api_key,
                "file_type": "json",
                "realtime_start": start,
                "realtime_end": end,
                "include_release_dates_with_no_data": "true",
            }
            try:
                data = await http_client.get_json(self.BASE_URL, params=params)
            except HttpError as exc:
                logger.warning("[fred-calendar] failed for release %s: %s", release_id, exc)
                continue

            for entry in (data or {}).get("release_dates", []):
                date_str = entry.get("date")
                if not date_str:
                    continue
                try:
                    event_date = datetime.strptime(date_str, "%Y-%m-%d").replace(tzinfo=timezone.utc)
                except ValueError:
                    continue
                events.append(
                    CalendarEvent(
                        name=label,
                        country="US",
                        date=event_date,
                        source="FRED",
                        importance="HIGH",
                        note="Exact intraday release time not provided by FRED; check bls.gov/bea.gov for release time.",
                    )
                )

        events.sort(key=lambda e: e.date)
        return events


class TradingEconomicsProvider(CalendarProvider):
    """Stub adapter — TradingEconomics' calendar API requires a paid
    subscription for meaningful access; the free/guest key only returns
    a small sample dataset. We do not attempt to work around that. This
    adapter simply reports unavailable unless a key is explicitly set,
    and if set, calls the documented endpoint as-is."""

    name = "tradingeconomics"
    BASE_URL = "https://api.tradingeconomics.com/calendar"

    def is_available(self) -> bool:
        return bool(secrets.tradingeconomics_key)

    async def get_events(self, days_ahead: int = 14, days_back: int = 3) -> List[CalendarEvent]:
        if not self.is_available():
            return []

        now = datetime.now(timezone.utc)
        start = (now - timedelta(days=days_back)).strftime("%Y-%m-%d")
        end = (now + timedelta(days=days_ahead)).strftime("%Y-%m-%d")
        params = {"c": secrets.tradingeconomics_key, "d1": start, "d2": end}

        try:
            data = await http_client.get_json(self.BASE_URL, params=params)
        except HttpError as exc:
            logger.warning("[tradingeconomics] fetch failed: %s", exc)
            return []

        events: List[CalendarEvent] = []
        for entry in data or []:
            try:
                event_date = datetime.strptime(entry["Date"][:19], "%Y-%m-%dT%H:%M:%S").replace(
                    tzinfo=timezone.utc
                )
            except (KeyError, ValueError):
                continue
            events.append(
                CalendarEvent(
                    name=entry.get("Event", "Unknown event"),
                    country=entry.get("Country", ""),
                    date=event_date,
                    source="TradingEconomics",
                    importance=str(entry.get("Importance", "MEDIUM")),
                )
            )
        return events


PROVIDERS = {
    "fred": FredReleaseCalendarProvider(),
    "tradingeconomics": TradingEconomicsProvider(),
}


async def get_calendar_events(provider_name: str, days_ahead: int = 14, days_back: int = 3) -> List[CalendarEvent]:
    provider = PROVIDERS.get(provider_name)
    if provider is None:
        logger.warning("Unknown calendar provider: %s", provider_name)
        return []
    if not provider.is_available():
        logger.info("[%s] calendar provider not configured.", provider_name)
        return []
    return await provider.get_events(days_ahead=days_ahead, days_back=days_back)
