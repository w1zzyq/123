"""
Shared async HTTP client with timeout, exponential backoff retries and
consistent error handling. Used by every data source adapter so that one
flaky API never brings the whole aggregator down.
"""
from __future__ import annotations

import asyncio
import random
from typing import Any, Optional

import aiohttp

from app.utils.logger import get_logger

logger = get_logger(__name__)

DEFAULT_TIMEOUT = aiohttp.ClientTimeout(total=15, connect=6)


class HttpError(Exception):
    """Raised when an HTTP request ultimately fails after all retries."""


class HttpClient:
    """
    Thin wrapper around aiohttp.ClientSession with:
      - configurable timeout
      - exponential backoff + jitter retries
      - shared session reuse (call `close()` on shutdown)
    """

    def __init__(self, timeout: aiohttp.ClientTimeout = DEFAULT_TIMEOUT, max_retries: int = 3):
        self._timeout = timeout
        self._max_retries = max_retries
        self._session: Optional[aiohttp.ClientSession] = None
        self._lock = asyncio.Lock()

    async def _get_session(self) -> aiohttp.ClientSession:
        async with self._lock:
            if self._session is None or self._session.closed:
                self._session = aiohttp.ClientSession(timeout=self._timeout)
            return self._session

    async def close(self) -> None:
        if self._session and not self._session.closed:
            await self._session.close()

    async def get_text(self, url: str, headers: Optional[dict] = None, params: Optional[dict] = None) -> str:
        return await self._request_with_retry("GET", url, headers=headers, params=params, mode="text")

    async def get_json(self, url: str, headers: Optional[dict] = None, params: Optional[dict] = None) -> Any:
        return await self._request_with_retry("GET", url, headers=headers, params=params, mode="json")

    async def post_json(
        self, url: str, headers: Optional[dict] = None, json_body: Optional[dict] = None
    ) -> Any:
        return await self._request_with_retry("POST", url, headers=headers, json_body=json_body, mode="json")

    async def _request_with_retry(
        self,
        method: str,
        url: str,
        headers: Optional[dict] = None,
        params: Optional[dict] = None,
        json_body: Optional[dict] = None,
        mode: str = "text",
    ) -> Any:
        session = await self._get_session()
        last_exc: Optional[Exception] = None

        for attempt in range(1, self._max_retries + 1):
            try:
                async with session.request(
                    method, url, headers=headers, params=params, json=json_body
                ) as resp:
                    if resp.status >= 500:
                        raise HttpError(f"Server error {resp.status} for {url}")
                    if resp.status == 429:
                        raise HttpError(f"Rate limited (429) for {url}")
                    if resp.status >= 400:
                        text = await resp.text()
                        raise HttpError(f"Client error {resp.status} for {url}: {text[:200]}")

                    if mode == "json":
                        return await resp.json(content_type=None)
                    return await resp.text()

            except (aiohttp.ClientError, asyncio.TimeoutError, HttpError) as exc:
                last_exc = exc
                if attempt == self._max_retries:
                    break
                backoff = min(2 ** attempt, 20) + random.uniform(0, 1)
                logger.warning(
                    "Request to %s failed (attempt %d/%d): %s. Retrying in %.1fs",
                    url, attempt, self._max_retries, exc, backoff,
                )
                await asyncio.sleep(backoff)

        logger.error("Request to %s failed after %d attempts: %s", url, self._max_retries, last_exc)
        raise HttpError(str(last_exc)) from last_exc


# Module-level singleton reused across the app.
http_client = HttpClient()
