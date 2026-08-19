"""
Main window: assembles the dashboard (ticker strip + news feed with
filters), Economic Calendar tab, Market Data tab, and Settings tab.
"""
from __future__ import annotations

import asyncio
import concurrent.futures
from typing import Any, Dict, List

from PySide6.QtCore import Qt, QTimer
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDoubleSpinBox,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMainWindow,
    QMessageBox,
    QPushButton,
    QScrollArea,
    QSpinBox,
    QTabWidget,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from app.config.settings import user_settings, secrets
from app.database import db
from app.gui.widgets.news_card import NewsCardWidget
from app.gui.widgets.ticker import TickerWidget
from app.gui.worker import BackendThread
from app.market.assets import TRACKED_ASSETS
from app.utils.logger import get_logger

logger = get_logger(__name__)


class DashboardTab(QWidget):
    def __init__(self, main_window: "MainWindow", parent=None):
        super().__init__(parent)
        self.main_window = main_window
        self._build_ui()

    def _build_ui(self) -> None:
        root = QVBoxLayout(self)

        # --- Top ticker strip (Gold, Silver, EURUSD, USDJPY highlighted) ---
        self.ticker_strip = QHBoxLayout()
        self.tickers: Dict[str, TickerWidget] = {}
        for asset in TRACKED_ASSETS[:4]:
            widget = TickerWidget(asset["symbol"], asset["display_name"])
            self.tickers[asset["symbol"]] = widget
            self.ticker_strip.addWidget(widget)
        root.addLayout(self.ticker_strip)

        # --- Filters row ---
        filters = QHBoxLayout()
        self.search_box = QLineEdit()
        self.search_box.setPlaceholderText("Search news…")
        self.search_box.returnPressed.connect(self.reload_news)
        filters.addWidget(self.search_box, 3)

        self.importance_filter = QComboBox()
        self.importance_filter.addItems(["All importance", "VERY_HIGH", "HIGH", "MEDIUM", "LOW"])
        self.importance_filter.currentIndexChanged.connect(self.reload_news)
        filters.addWidget(self.importance_filter, 1)

        self.direction_filter = QComboBox()
        self.direction_filter.addItems(["All directions", "BULLISH", "BEARISH", "NEUTRAL"])
        self.direction_filter.currentIndexChanged.connect(self.reload_news)
        filters.addWidget(self.direction_filter, 1)

        self.source_filter = QLineEdit()
        self.source_filter.setPlaceholderText("Filter by source…")
        self.source_filter.returnPressed.connect(self.reload_news)
        filters.addWidget(self.source_filter, 1)

        analyze_btn = QPushButton("Analyze now")
        analyze_btn.clicked.connect(self.main_window.trigger_manual_cycle)
        filters.addWidget(analyze_btn)

        refresh_btn = QPushButton("Refresh")
        refresh_btn.clicked.connect(self.reload_news)
        filters.addWidget(refresh_btn)

        root.addLayout(filters)

        # --- News feed (scrollable list of cards) ---
        self.feed_scroll = QScrollArea()
        self.feed_scroll.setWidgetResizable(True)
        self.feed_container = QWidget()
        self.feed_layout = QVBoxLayout(self.feed_container)
        self.feed_layout.setAlignment(Qt.AlignTop)
        self.feed_layout.setSpacing(8)
        self.feed_scroll.setWidget(self.feed_container)
        root.addWidget(self.feed_scroll, 1)

        # --- Source status strip ---
        self.status_label = QLabel("Sources: —")
        self.status_label.setObjectName("NewsMeta")
        root.addWidget(self.status_label)

    def reload_news(self) -> None:
        importance = self.importance_filter.currentText()
        direction = self.direction_filter.currentText()
        source = self.source_filter.text().strip() or None
        search = self.search_box.text().strip() or None

        importance = None if importance.startswith("All") else importance
        direction = None if direction.startswith("All") else direction

        self.main_window.load_news_async(importance, direction, source, search)

    def render_news(self, rows: List[Dict[str, Any]]) -> None:
        while self.feed_layout.count():
            child = self.feed_layout.takeAt(0)
            if child.widget():
                child.widget().deleteLater()

        if not rows:
            empty = QLabel("No news matches the current filters yet.")
            empty.setObjectName("NewsMeta")
            self.feed_layout.addWidget(empty)
            return

        for row in rows:
            self.feed_layout.addWidget(NewsCardWidget(row))

    def update_tickers(self, quotes: Dict[str, Any]) -> None:
        for symbol, widget in self.tickers.items():
            quote = quotes.get(symbol)
            if quote:
                widget.update_quote(quote)

    def update_source_status(self, statuses: List[Dict[str, Any]]) -> None:
        parts = []
        for s in statuses:
            icon = "🟢" if s.get("status") == "OK" else "🔴"
            parts.append(f"{icon} {s.get('source_name')}")
        self.status_label.setText("Sources: " + ("  ".join(parts) if parts else "—"))


class MarketDataTab(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        layout = QVBoxLayout(self)
        grid = QGridLayout()
        self.tickers: Dict[str, TickerWidget] = {}
        for i, asset in enumerate(TRACKED_ASSETS):
            widget = TickerWidget(asset["symbol"], asset["display_name"])
            self.tickers[asset["symbol"]] = widget
            grid.addWidget(widget, i // 3, i % 3)
        layout.addLayout(grid)
        layout.addStretch()

    def update_tickers(self, quotes: Dict[str, Any]) -> None:
        for symbol, widget in self.tickers.items():
            quote = quotes.get(symbol)
            if quote:
                widget.update_quote(quote)


class CalendarTab(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        layout = QVBoxLayout(self)
        self.table = QTableWidget(0, 4)
        self.table.setHorizontalHeaderLabels(["Date", "Country", "Event", "Source"])
        self.table.horizontalHeader().setStretchLastSection(True)
        self.table.setEditTriggers(QTableWidget.NoEditTriggers)
        layout.addWidget(self.table)
        self.note_label = QLabel(
            "Note: free calendar coverage is U.S.-focused (FRED release dates). "
            "Configure TRADINGECONOMICS_KEY in Settings for broader/global coverage."
        )
        self.note_label.setObjectName("NewsMeta")
        self.note_label.setWordWrap(True)
        layout.addWidget(self.note_label)

    def update_events(self, events: List[Any]) -> None:
        self.table.setRowCount(len(events))
        for row, event in enumerate(events):
            self.table.setItem(row, 0, QTableWidgetItem(event.date.strftime("%Y-%m-%d")))
            self.table.setItem(row, 1, QTableWidgetItem(event.country))
            self.table.setItem(row, 2, QTableWidgetItem(event.name))
            self.table.setItem(row, 3, QTableWidgetItem(event.source))


class SettingsTab(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        layout = QVBoxLayout(self)

        layout.addWidget(QLabel("<b>Notifications</b>"))
        row1 = QHBoxLayout()
        self.notif_enabled = QCheckBox("Enabled")
        self.notif_enabled.setChecked(user_settings.get("notifications.enabled", True))
        self.notif_enabled.stateChanged.connect(
            lambda v: user_settings.set("notifications.enabled", bool(v))
        )
        row1.addWidget(self.notif_enabled)

        self.notif_mode = QComboBox()
        self.notif_mode.addItems(["VERY_HIGH_ONLY", "VERY_HIGH_AND_HIGH", "ALL"])
        self.notif_mode.setCurrentText(user_settings.get("notifications.mode", "VERY_HIGH_AND_HIGH"))
        self.notif_mode.currentTextChanged.connect(lambda v: user_settings.set("notifications.mode", v))
        row1.addWidget(self.notif_mode)

        self.notif_sound = QCheckBox("Sound")
        self.notif_sound.setChecked(user_settings.get("notifications.sound", True))
        self.notif_sound.stateChanged.connect(lambda v: user_settings.set("notifications.sound", bool(v)))
        row1.addWidget(self.notif_sound)
        layout.addLayout(row1)

        row2 = QHBoxLayout()
        row2.addWidget(QLabel("Min confidence:"))
        self.min_confidence = QDoubleSpinBox()
        self.min_confidence.setRange(0.0, 1.0)
        self.min_confidence.setSingleStep(0.05)
        self.min_confidence.setValue(user_settings.get("notifications.min_confidence", 0.6))
        self.min_confidence.valueChanged.connect(lambda v: user_settings.set("notifications.min_confidence", v))
        row2.addWidget(self.min_confidence)

        row2.addWidget(QLabel("News refresh (sec):"))
        self.refresh_interval = QSpinBox()
        self.refresh_interval.setRange(15, 3600)
        self.refresh_interval.setValue(user_settings.get("refresh_interval_seconds", 120))
        self.refresh_interval.valueChanged.connect(lambda v: user_settings.set("refresh_interval_seconds", v))
        row2.addWidget(self.refresh_interval)
        layout.addLayout(row2)

        layout.addWidget(QLabel("<b>News sources</b>"))
        sources_grid = QGridLayout()
        self._source_checkboxes = {}
        enabled_sources = user_settings.get("enabled_news_sources", {})
        for i, (name, enabled) in enumerate(enabled_sources.items()):
            cb = QCheckBox(name)
            cb.setChecked(enabled)
            cb.stateChanged.connect(lambda v, n=name: user_settings.set(f"enabled_news_sources.{n}", bool(v)))
            sources_grid.addWidget(cb, i // 3, i % 3)
            self._source_checkboxes[name] = cb
        layout.addLayout(sources_grid)

        layout.addWidget(QLabel("<b>API keys</b> (configured via .env — restart required after changes)"))
        keys_status = secrets.configured_sources()
        for name, configured in keys_status.items():
            icon = "🟢 configured" if configured else "🔴 not configured"
            layout.addWidget(QLabel(f"{name}: {icon}"))

        layout.addStretch()


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("XAUUSD News Monitor")
        self.resize(1100, 780)

        self.backend = BackendThread()
        self._connect_backend_signals()

        self.tabs = QTabWidget()
        self.dashboard_tab = DashboardTab(self)
        self.calendar_tab = CalendarTab()
        self.market_tab = MarketDataTab()
        self.settings_tab = SettingsTab()

        self.tabs.addTab(self.dashboard_tab, "Dashboard")
        self.tabs.addTab(self.calendar_tab, "Economic Calendar")
        self.tabs.addTab(self.market_tab, "Market Data")
        self.tabs.addTab(self.settings_tab, "Settings")
        self.setCentralWidget(self.tabs)

        self._all_rows_cache: List[Dict[str, Any]] = []

        self.backend.start()

        # Initial load from DB (in case of restart with existing history).
        QTimer.singleShot(500, self.dashboard_tab.reload_news)

    def _connect_backend_signals(self) -> None:
        self.backend.worker.news_batch_ready.connect(self._on_news_batch_ready)
        self.backend.worker.market_updated.connect(self._on_market_updated)
        self.backend.worker.calendar_updated.connect(self._on_calendar_updated)
        self.backend.worker.source_status_updated.connect(self._on_source_status_updated)
        self.backend.worker.signal_fired.connect(self._on_signal_fired)
        self.backend.worker.log_message.connect(lambda msg: logger.warning(msg))

    def _on_news_batch_ready(self, rows: List[Dict[str, Any]]) -> None:
        self.dashboard_tab.reload_news()

    def _on_market_updated(self, quotes: Dict[str, Any]) -> None:
        self.dashboard_tab.update_tickers(quotes)
        self.market_tab.update_tickers(quotes)

    def _on_calendar_updated(self, events: List[Any]) -> None:
        self.calendar_tab.update_events(events)

    def _on_source_status_updated(self, statuses: List[Dict[str, Any]]) -> None:
        self.dashboard_tab.update_source_status(statuses)

    def _on_signal_fired(self, row: Dict[str, Any]) -> None:
        logger.info("Signal fired: %s [%s/%s]", row.get("title"), row.get("importance"), row.get("direction"))

    def trigger_manual_cycle(self) -> None:
        # The background loops already run continuously; forcing an
        # immediate synchronous cross-thread cycle safely would need more
        # plumbing than a single button justifies here, so this simply
        # confirms a cycle is already scheduled shortly.
        QMessageBox.information(
            self,
            "Analyze",
            "A news collection + AI analysis cycle is already running continuously in the "
            "background (see Settings for the refresh interval). New items will appear here "
            "automatically as soon as they're analyzed.",
        )

    def load_news_async(self, importance, direction, source, search) -> None:
        async def _load():
            return await db.fetch_news(limit=300, importance=importance, direction=direction, source=source, search=search)

        # DB access is async (wraps sqlite3 via asyncio.to_thread); run it
        # to completion on a short-lived executor thread so the GUI thread
        # never blocks on the *creation* of an event loop, and so we don't
        # need to couple this call to the backend worker's own loop.
        with concurrent.futures.ThreadPoolExecutor(max_workers=1) as pool:
            future = pool.submit(asyncio.run, _load())
            rows = future.result()

        self.dashboard_tab.render_news(rows)

    def closeEvent(self, event) -> None:
        self.backend.stop()
        super().closeEvent(event)
