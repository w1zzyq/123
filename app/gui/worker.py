"""
Bridges the asyncio-based backend (news aggregation, AI analysis, market
data, calendar) with the Qt GUI thread.

Runs its own asyncio event loop on a dedicated QThread. All cross-thread
communication happens via Qt signals (thread-safe by design), so the GUI
never touches asyncio objects directly and the backend never touches
Qt widgets directly.
"""
from __future__ import annotations

import asyncio
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from PySide6.QtCore import QObject, QThread, Signal

from app.ai.analyzer import analyze_news_item
from app.calendar.economic_calendar import get_calendar_events
from app.config.settings import user_settings
from app.database import db
from app.market.manager import market_data_manager
from app.news.aggregator import run_collection_cycle
from app.notifications.windows_notify import send_signal_notification, should_notify
from app.utils.logger import get_logger

logger = get_logger(__name__)


def _format_market_context(quotes: Dict[str, Any]) -> str:
    lines = []
    for symbol, quote in quotes.items():
        if quote.price is not None:
            lines.append(f"{symbol}: {quote.price:.3f}")
    return ", ".join(lines)


class BackendWorker(QObject):
    news_batch_ready = Signal(list)       # list[dict] fully-analyzed news rows
    market_updated = Signal(dict)         # symbol -> MarketQuote
    calendar_updated = Signal(list)       # list[CalendarEvent]
    source_status_updated = Signal(list)  # list[dict]
    signal_fired = Signal(dict)           # single VERY_HIGH/HIGH item, for toast + history
    log_message = Signal(str)
    cycle_finished = Signal()

    def __init__(self) -> None:
        super().__init__()
        self._running = False
        self._latest_quotes: Dict[str, Any] = {}

    # -- entry point run on the worker thread -----------------------------
    def start(self) -> None:
        asyncio.run(self._main_loop())

    async def _main_loop(self) -> None:
        await asyncio.to_thread(db.init_db)
        self._running = True

        market_task = asyncio.create_task(self._market_loop())
        calendar_task = asyncio.create_task(self._calendar_loop())
        news_task = asyncio.create_task(self._news_loop())

        await asyncio.gather(market_task, calendar_task, news_task)

    def stop(self) -> None:
        self._running = False

    async def _news_loop(self) -> None:
        while self._running:
            try:
                await self._run_news_cycle()
            except Exception as exc:  # noqa: BLE001 - top-level loop must never die
                logger.exception("News cycle crashed unexpectedly: %s", exc)
                self.log_message.emit(f"News cycle error: {exc}")

            interval = user_settings.get("refresh_interval_seconds", 120)
            await asyncio.sleep(max(15, int(interval)))

    async def _run_news_cycle(self) -> None:
        new_items = await run_collection_cycle()
        status = await db.fetch_source_status()
        self.source_status_updated.emit(status)

        if not new_items:
            self.cycle_finished.emit()
            return

        market_context = _format_market_context(self._latest_quotes)
        analyzed_rows: List[Dict[str, Any]] = []

        for item in new_items:
            analysis = await analyze_news_item(
                title=item.raw.title,
                summary=item.raw.summary,
                published_at=item.raw.published_at.isoformat(),
                source=item.raw.source,
                category=item.raw.category,
                market_context=market_context,
            )
            await db.update_ai_analysis(item.news_id, analysis)

            row = {
                "id": item.news_id,
                "title": item.raw.title,
                "url": item.raw.url,
                "source": item.raw.source,
                "published_at": item.raw.published_at.isoformat(),
                "category": item.raw.category,
                **analysis,
            }
            analyzed_rows.append(row)

            importance = analysis.get("importance", "LOW")
            confidence = analysis.get("confidence", 0.0)
            if should_notify(importance, confidence):
                await send_signal_notification(
                    title=item.raw.title,
                    importance=importance,
                    direction=analysis.get("direction", "NEUTRAL"),
                    confidence=confidence,
                    reason=analysis.get("reason", ""),
                )
                await db.mark_notified(item.news_id)
                await db.record_signal(
                    item.news_id,
                    importance,
                    analysis.get("direction", "NEUTRAL"),
                    confidence,
                    item.raw.title,
                    datetime.now(timezone.utc).isoformat(),
                )
                self.signal_fired.emit(row)

        self.news_batch_ready.emit(analyzed_rows)
        self.cycle_finished.emit()

    async def _market_loop(self) -> None:
        while self._running:
            try:
                quotes = await market_data_manager.refresh_all()
                self._latest_quotes = quotes
                self.market_updated.emit(quotes)
            except Exception as exc:  # noqa: BLE001
                logger.exception("Market refresh crashed: %s", exc)
                self.log_message.emit(f"Market data error: {exc}")

            interval = user_settings.get("market_refresh_interval_seconds", 30)
            await asyncio.sleep(max(10, int(interval)))

    async def _calendar_loop(self) -> None:
        while self._running:
            try:
                provider = user_settings.get("economic_calendar_provider", "fred")
                events = await get_calendar_events(provider)
                self.calendar_updated.emit(events)
            except Exception as exc:  # noqa: BLE001
                logger.exception("Calendar refresh crashed: %s", exc)
                self.log_message.emit(f"Calendar error: {exc}")

            await asyncio.sleep(6 * 3600)  # calendar data changes rarely; refresh every 6h


class BackendThread:
    """Convenience wrapper owning the QThread + BackendWorker lifecycle."""

    def __init__(self) -> None:
        self.thread = QThread()
        self.worker = BackendWorker()
        self.worker.moveToThread(self.thread)
        self.thread.started.connect(self.worker.start)

    def start(self) -> None:
        self.thread.start()

    def stop(self) -> None:
        self.worker.stop()
        self.thread.quit()
        self.thread.wait(3000)
