"""
Common data structures and the abstract interface every news source
adapter must implement. Adding a new source = subclassing `NewsSource`
and registering it in `aggregator.py` — nothing else in the app needs
to change.
"""
from __future__ import annotations

import hashlib
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import List, Optional


@dataclass
class RawNewsItem:
    """A single news item as fetched from a source, before dedup/AI analysis."""

    title: str
    url: str
    source: str
    published_at: datetime
    summary: str = ""
    category: str = "general"

    def url_hash(self) -> str:
        """Stable hash used for dedup, independent of tracking query params."""
        normalized = self.url.split("?")[0].strip().lower()
        return hashlib.sha256(normalized.encode("utf-8")).hexdigest()

    def title_fingerprint(self) -> str:
        """Coarse fingerprint of the title for near-duplicate detection
        across sources that publish the same wire story with different URLs."""
        words = [w.lower() for w in self.title.split() if len(w) > 3]
        return " ".join(sorted(set(words)))


class NewsSource(ABC):
    """Abstract base for all news/data adapters (RSS feeds, REST APIs, ...)."""

    #: Unique, stable key used in settings / DB (e.g. "federal_reserve").
    name: str = "base"
    #: Human readable label shown in the GUI.
    display_name: str = "Base Source"
    #: True if this source requires an API key that may not be configured.
    requires_api_key: bool = False

    @abstractmethod
    async def fetch(self) -> List[RawNewsItem]:
        """Fetch the latest items from this source. Must not raise on
        network failure — catch internally and return [] while logging,
        OR let the aggregator handle/record the exception (aggregator
        wraps every source call in try/except regardless)."""
        raise NotImplementedError

    def is_available(self) -> bool:
        """Whether this source is configured/usable (e.g. has an API key)."""
        return True
