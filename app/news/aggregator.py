"""
The aggregator is the orchestration layer for news collection:

  1. Calls every enabled source concurrently.
  2. Never lets one failing source break the run (each call is isolated).
  3. Records per-source health (last success / last error) to the DB.
  4. Deduplicates against what's already stored (by URL hash) and against
     near-duplicate titles seen in the *same* run (different sources
     covering the same wire story), merging their source names together.
  5. Persists genuinely new items and returns them so the caller (main
     loop) can hand them off to the AI analyzer.
"""
from __future__ import annotations

import asyncio
from dataclasses import dataclass
from datetime import datetime, timezone
from difflib import SequenceMatcher
from typing import Dict, List

from app.config.settings import user_settings
from app.database import db
from app.news.api import ALL_API_SOURCES
from app.news.base import NewsSource, RawNewsItem
from app.news.rss import ALL_RSS_SOURCES
from app.utils.logger import get_logger

logger = get_logger(__name__)

TITLE_SIMILARITY_THRESHOLD = 0.82


def _all_sources() -> Dict[str, NewsSource]:
    sources = ALL_RSS_SOURCES + ALL_API_SOURCES
    return {s.name: s for s in sources}


def _enabled_sources() -> List[NewsSource]:
    all_sources = _all_sources()
    enabled_names = set(user_settings.enabled_news_sources())
    return [s for name, s in all_sources.items() if name in enabled_names and s.is_available()]


async def _fetch_one(source: NewsSource) -> List[RawNewsItem]:
    """Isolated fetch: any exception is logged, recorded, and swallowed
    so it can never take down the aggregation run."""
    now_iso = datetime.now(timezone.utc).isoformat()
    try:
        items = await source.fetch()
        await db.update_source_status(source.name, success=True, error=None, timestamp=now_iso)
        logger.info("[%s] fetched %d items", source.name, len(items))
        return items
    except Exception as exc:  # noqa: BLE001 - intentional broad catch, isolate one source's failure
        await db.update_source_status(source.name, success=False, error=str(exc), timestamp=now_iso)
        logger.error("[%s] source failed, skipping this cycle: %s", source.name, exc)
        return []


def _titles_similar(a: str, b: str) -> bool:
    return SequenceMatcher(None, a.lower(), b.lower()).ratio() >= TITLE_SIMILARITY_THRESHOLD


@dataclass
class NewItem:
    news_id: int
    raw: RawNewsItem


async def run_collection_cycle() -> List[NewItem]:
    """Fetch from every enabled source, dedup, persist, return new items."""
    sources = _enabled_sources()
    if not sources:
        logger.warning("No enabled/available news sources configured.")
        return []

    results = await asyncio.gather(*(_fetch_one(s) for s in sources))
    flat: List[RawNewsItem] = [item for batch in results for item in batch]

    # Within-run near-duplicate grouping (same story, multiple outlets).
    groups: List[List[RawNewsItem]] = []
    for item in flat:
        placed = False
        for group in groups:
            if _titles_similar(item.title, group[0].title):
                group.append(item)
                placed = True
                break
        if not placed:
            groups.append([item])

    new_items: List[NewItem] = []
    now_iso = datetime.now(timezone.utc).isoformat()

    for group in groups:
        primary = group[0]
        url_hash = primary.url_hash()
        existing_id = await db.news_exists(url_hash)

        if existing_id is None:
            news_id = await db.insert_news(
                {
                    "url": primary.url,
                    "url_hash": url_hash,
                    "title": primary.title,
                    "summary": primary.summary,
                    "source": primary.source,
                    "merged_sources": "",
                    "category": primary.category,
                    "published_at": primary.published_at.isoformat(),
                    "fetched_at": now_iso,
                }
            )
            new_items.append(NewItem(news_id=news_id, raw=primary))
        else:
            news_id = existing_id

        # Merge every other source in the group (and any that map to an
        # already-existing DB row) as a confirming source.
        for extra in group[1:]:
            if extra.source != primary.source:
                await db.merge_source(news_id, extra.source)

    logger.info("Collection cycle: %d raw items -> %d new unique stories", len(flat), len(new_items))
    return new_items
