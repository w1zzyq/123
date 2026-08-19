"""
API-key based news sources. These are optional: if the key is missing
from `.env`, `is_available()` returns False and the aggregator simply
skips this source (the app keeps working with RSS-only sources).
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import List

from app.config.settings import secrets
from app.news.base import NewsSource, RawNewsItem
from app.utils.http_client import http_client, HttpError
from app.utils.logger import get_logger

logger = get_logger(__name__)

# Keywords used to keep NewsAPI's broad "everything" search focused on
# things that can actually move XAUUSD, instead of unrelated headlines.
GOLD_RELEVANT_QUERY = (
    '(gold OR XAUUSD OR "Federal Reserve" OR Fed OR Powell OR inflation OR CPI OR '
    '"interest rate" OR "interest rates" OR "Treasury yields" OR DXY OR "dollar index" OR '
    'geopolitical OR sanctions OR "trade war" OR China OR "central bank")'
)


class NewsAPISource(NewsSource):
    """Adapter for newsapi.org's `/v2/everything` endpoint (free dev tier
    allows a limited number of requests/day — see README for signup)."""

    name = "newsapi"
    display_name = "NewsAPI.org"
    requires_api_key = True

    BASE_URL = "https://newsapi.org/v2/everything"

    def is_available(self) -> bool:
        return bool(secrets.newsapi_key)

    async def fetch(self) -> List[RawNewsItem]:
        if not self.is_available():
            logger.debug("NewsAPI key not configured, skipping.")
            return []

        since = (datetime.now(timezone.utc) - timedelta(hours=6)).strftime("%Y-%m-%dT%H:%M:%S")
        params = {
            "q": GOLD_RELEVANT_QUERY,
            "language": "en",
            "sortBy": "publishedAt",
            "from": since,
            "pageSize": "50",
            "apiKey": secrets.newsapi_key,
        }

        try:
            data = await http_client.get_json(self.BASE_URL, params=params)
        except HttpError as exc:
            logger.warning("[newsapi] fetch failed: %s", exc)
            raise

        if not isinstance(data, dict) or data.get("status") != "ok":
            logger.warning("[newsapi] unexpected response: %s", str(data)[:200])
            return []

        items: List[RawNewsItem] = []
        for article in data.get("articles", []):
            title = (article.get("title") or "").strip()
            url = (article.get("url") or "").strip()
            if not title or not url:
                continue
            published_raw = article.get("publishedAt")
            try:
                published_at = datetime.strptime(published_raw, "%Y-%m-%dT%H:%M:%SZ").replace(
                    tzinfo=timezone.utc
                )
            except (TypeError, ValueError):
                published_at = datetime.now(timezone.utc)

            source_name = (article.get("source") or {}).get("name") or "NewsAPI"
            items.append(
                RawNewsItem(
                    title=title,
                    url=url,
                    source=source_name,
                    published_at=published_at,
                    summary=(article.get("description") or "")[:600],
                    category="market_news",
                )
            )
        return items


NEWSAPI_SOURCE = NewsAPISource()

ALL_API_SOURCES = [NEWSAPI_SOURCE]
