"""
A single news item rendered as a card, matching the layout sketched in
the spec (importance badge, title, direction, confidence, source/time).
"""
from __future__ import annotations

from typing import Any, Dict

from PySide6.QtCore import Qt
from PySide6.QtGui import QDesktopServices
from PySide6.QtCore import QUrl
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QPushButton, QVBoxLayout

IMPORTANCE_ICON = {"VERY_HIGH": "🔴", "HIGH": "🟠", "MEDIUM": "🟡", "LOW": "🟢"}
IMPORTANCE_OBJECT = {
    "VERY_HIGH": "ImportanceVeryHigh",
    "HIGH": "ImportanceHigh",
    "MEDIUM": "ImportanceMedium",
    "LOW": "ImportanceLow",
}
DIRECTION_ICON = {"BULLISH": "📈 BULLISH GOLD", "BEARISH": "📉 BEARISH GOLD", "NEUTRAL": "⚪ NEUTRAL"}
DIRECTION_OBJECT = {
    "BULLISH": "DirectionBullish",
    "BEARISH": "DirectionBearish",
    "NEUTRAL": "DirectionNeutral",
}


class NewsCardWidget(QFrame):
    def __init__(self, row: Dict[str, Any], parent=None):
        super().__init__(parent)
        self.setObjectName("NewsCard")
        self._row = row
        self._build_ui()

    def _build_ui(self) -> None:
        layout = QVBoxLayout(self)
        layout.setContentsMargins(14, 10, 14, 10)
        layout.setSpacing(4)

        importance = (self._row.get("importance") or "LOW").upper()
        direction = (self._row.get("direction") or "NEUTRAL").upper()
        confidence = self._row.get("confidence") or 0.0
        ai_status = self._row.get("ai_status", "DONE")

        top_row = QHBoxLayout()
        badge = QLabel(f"{IMPORTANCE_ICON.get(importance, '')} {importance.replace('_', ' ')}")
        badge.setObjectName(IMPORTANCE_OBJECT.get(importance, "ImportanceLow"))
        top_row.addWidget(badge)
        top_row.addStretch()

        if ai_status != "DONE":
            status_label = QLabel(f"AI: {ai_status}")
            status_label.setObjectName("NewsMeta")
            top_row.addWidget(status_label)

        layout.addLayout(top_row)

        title_label = QLabel(self._row.get("title", ""))
        title_label.setObjectName("NewsTitle")
        title_label.setWordWrap(True)
        layout.addWidget(title_label)

        mid_row = QHBoxLayout()
        direction_label = QLabel(DIRECTION_ICON.get(direction, direction))
        direction_label.setObjectName(DIRECTION_OBJECT.get(direction, "DirectionNeutral"))
        mid_row.addWidget(direction_label)

        conf_label = QLabel(f"Confidence: {int(confidence * 100)}%")
        conf_label.setObjectName("NewsMeta")
        mid_row.addWidget(conf_label)
        mid_row.addStretch()
        layout.addLayout(mid_row)

        reason = self._row.get("reason", "")
        if reason:
            reason_label = QLabel(reason)
            reason_label.setObjectName("NewsMeta")
            reason_label.setWordWrap(True)
            layout.addWidget(reason_label)

        bottom_row = QHBoxLayout()
        source = self._row.get("source", "")
        merged = self._row.get("merged_sources", "")
        sources_text = source
        if merged:
            extra = [s for s in merged.split("|") if s and s != source]
            if extra:
                sources_text = " + ".join([source] + extra)

        published_at = self._row.get("published_at", "")
        time_part = published_at[11:16] if len(published_at) >= 16 else published_at
        meta_label = QLabel(f"{sources_text} • {time_part}")
        meta_label.setObjectName("NewsMeta")
        bottom_row.addWidget(meta_label)
        bottom_row.addStretch()

        open_btn = QPushButton("Open source")
        open_btn.setCursor(Qt.PointingHandCursor)
        open_btn.clicked.connect(self._open_source)
        bottom_row.addWidget(open_btn)

        layout.addLayout(bottom_row)

    def _open_source(self) -> None:
        url = self._row.get("url")
        if url:
            QDesktopServices.openUrl(QUrl(url))
