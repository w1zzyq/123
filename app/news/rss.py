"""
RSS/Atom based news sources. These require no API key and are the most
reliable free channel for official central-bank communications and
general market news headlines.

Feed URLs are the publicly documented RSS endpoints for each
organization at the time this was written. If an organization changes
its feed URL, update it here — the rest of the app is unaffected.
"""
from __future__ import annotations

from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from typing import List, Optional

import feedparser

from app.news.base import NewsSource, RawNewsItem
from app.utils.http_client import http_client, HttpError
from app.utils.logger import get_logger

logger = get_logger(__name__)


def _parse_entry_date(entry) -> datetime:
    for key in ("published", "updated", "pubDate"):
        value = entry.get(key)
        if value:
            try:
                return parsedate_to_datetime(value).astimezone(timezone.utc)
            except (TypeError, ValueError):
                pass
    for key in ("published_parsed", "updated_parsed"):
        struct = entry.get(key)
        if struct:
            try:
                return datetime(*struct[:6], tzinfo=timezone.utc)
            except (TypeError, ValueError):
                pass
    return datetime.now(timezone.utc)


class RSSSource(NewsSource):
    """Generic RSS/Atom feed adapter. Fetches raw XML ourselves (via the
    shared retrying HTTP client) then hands it to feedparser for parsing,
    so we keep our timeout/backoff/error-handling behavior instead of
    feedparser's own (much weaker) fetching."""

    def __init__(self, name: str, display_name: str, feed_url: str, category: str = "general", max_items: int = 25):
        self.name = name
        self.display_name = display_name
        self.feed_url = feed_url
        self.category = category
        self.max_items = max_items
        self.requires_api_key = False

    async def fetch(self) -> List[RawNewsItem]:
        try:
            raw_xml = await http_client.get_text(
                self.feed_url,
                headers={"User-Agent": "XAUUSD-News-Monitor/1.0 (+https://example.local)"},
            )
        except HttpError as exc:
            logger.warning("[%s] RSS fetch failed: %s", self.name, exc)
            raise

        parsed = feedparser.parse(raw_xml)
        items: List[RawNewsItem] = []
        for entry in parsed.entries[: self.max_items]:
            title = entry.get("title", "").strip()
            link = entry.get("link", "").strip()
            if not title or not link:
                continue
            summary = entry.get("summary", "") or entry.get("description", "")
            items.append(
                RawNewsItem(
                    title=title,
                    url=link,
                    source=self.display_name,
                    published_at=_parse_entry_date(entry),
                    summary=_strip_html(summary)[:600],
                    category=self.category,
                )
            )
        return items


def _strip_html(text: str) -> str:
    import re

    return re.sub(r"<[^>]+>", " ", text or "").replace("\xa0", " ").strip()


# ---------------------------------------------------------------------------
# Concrete official / free RSS sources.
# NOTE: verify these URLs periodically — publishers occasionally move feeds.
# ---------------------------------------------------------------------------

FEDERAL_RESERVE = RSSSource(
    name="federal_reserve",
    display_name="Federal Reserve",
    feed_url="https://www.federalreserve.gov/feeds/press_all.xml",
    category="central_bank",
)

ECB = RSSSource(
    name="ecb",
    display_name="European Central Bank",
    feed_url="https://www.ecb.europa.eu/rss/press.xml",
    category="central_bank",
)

BANK_OF_ENGLAND = RSSSource(
    name="boe",
    display_name="Bank of England",
    feed_url="https://www.bankofengland.co.uk/rss/news",
    category="central_bank",
)

CNBC_ECONOMY = RSSSource(
    name="cnbc",
    display_name="CNBC",
    feed_url="https://www.cnbc.com/id/20910258/device/rss/rss.html",  # Economy
    category="market_news",
)

MARKETWATCH_TOP = RSSSource(
    name="marketwatch",
    display_name="MarketWatch",
    feed_url="https://feeds.content.dowjones.io/public/rss/mw_topstories",
    category="market_news",
)

YAHOO_FINANCE = RSSSource(
    name="yahoo_finance",
    display_name="Yahoo Finance",
    feed_url="https://finance.yahoo.com/news/rssindex",
    category="market_news",
)

US_TREASURY = RSSSource(
    name="us_treasury",
    display_name="U.S. Treasury",
    feed_url="https://home.treasury.gov/rss/press-releases",
    category="official",
)

ALL_RSS_SOURCES = [
    FEDERAL_RESERVE,
    ECB,
    BANK_OF_ENGLAND,
    CNBC_ECONOMY,
    MARKETWATCH_TOP,
    YAHOO_FINANCE,
    US_TREASURY,
]
