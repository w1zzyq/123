"""
Small widget showing a single asset's price and rolling % changes.
"""
from __future__ import annotations

from typing import Optional

from PySide6.QtWidgets import QFrame, QGridLayout, QLabel

from app.market.base import MarketQuote


def _fmt_pct(value: Optional[float]) -> str:
    if value is None:
        return "N/A"
    sign = "+" if value >= 0 else ""
    return f"{sign}{value:.2f}%"


def _pct_object_name(value: Optional[float]) -> str:
    if value is None:
        return "PriceFlat"
    if value > 0:
        return "PriceUp"
    if value < 0:
        return "PriceDown"
    return "PriceFlat"


class TickerWidget(QFrame):
    def __init__(self, symbol: str, display_name: str, parent=None):
        super().__init__(parent)
        self.symbol = symbol
        self.setObjectName("NewsCard")  # reuse card styling

        layout = QGridLayout(self)
        layout.setContentsMargins(12, 8, 12, 8)

        self.name_label = QLabel(display_name)
        self.name_label.setObjectName("TickerSymbol")
        layout.addWidget(self.name_label, 0, 0, 1, 2)

        self.price_label = QLabel("N/A")
        self.price_label.setObjectName("TickerPrice")
        layout.addWidget(self.price_label, 1, 0, 1, 2)

        self.change_labels = {}
        windows = [("1m", "change_1m"), ("5m", "change_5m"), ("15m", "change_15m"), ("1h", "change_1h"), ("1d", "change_1d")]
        for col, (label, key) in enumerate(windows):
            l = QLabel(f"{label}: N/A")
            l.setObjectName("NewsMeta")
            layout.addWidget(l, 2, col)
            self.change_labels[key] = l

        self.updated_label = QLabel("Last update: —")
        self.updated_label.setObjectName("NewsMeta")
        layout.addWidget(self.updated_label, 3, 0, 1, 5)

    def update_quote(self, quote: MarketQuote) -> None:
        if quote.price is not None:
            self.price_label.setText(f"{quote.price:,.3f}")
        else:
            self.price_label.setText("N/A")

        for key, label_widget in self.change_labels.items():
            value = getattr(quote, key, None)
            label_widget.setText(f"{key.replace('change_', '')}: {_fmt_pct(value)}")
            label_widget.setObjectName(_pct_object_name(value))
            label_widget.style().unpolish(label_widget)
            label_widget.style().polish(label_widget)

        if quote.updated_at:
            self.updated_label.setText(f"Last update: {quote.updated_at.strftime('%H:%M:%S')} UTC")
        if quote.error:
            self.updated_label.setText(f"⚠ {quote.error}")
