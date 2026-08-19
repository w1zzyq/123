"""
Qt stylesheet (QSS) implementing a modern dark theme.
"""

DARK_STYLESHEET = """
QWidget {
    background-color: #0f1115;
    color: #e6e6e6;
    font-family: 'Segoe UI', sans-serif;
    font-size: 13px;
}

QMainWindow {
    background-color: #0f1115;
}

QTabWidget::pane {
    border: 1px solid #23262e;
    background-color: #14161c;
    border-radius: 6px;
}

QTabBar::tab {
    background-color: #14161c;
    color: #9aa0ab;
    padding: 8px 18px;
    border: none;
    margin-right: 2px;
}

QTabBar::tab:selected {
    background-color: #1c1f27;
    color: #ffd166;
    font-weight: 600;
    border-bottom: 2px solid #ffd166;
}

QLineEdit, QComboBox, QSpinBox, QDoubleSpinBox {
    background-color: #1a1d24;
    border: 1px solid #2b2f3a;
    border-radius: 4px;
    padding: 5px 8px;
    color: #e6e6e6;
}

QPushButton {
    background-color: #23262e;
    border: 1px solid #333844;
    border-radius: 5px;
    padding: 6px 14px;
    color: #e6e6e6;
}

QPushButton:hover {
    background-color: #2b2f3a;
    border-color: #ffd166;
}

QPushButton:pressed {
    background-color: #1a1d24;
}

QScrollArea {
    border: none;
}

QScrollBar:vertical {
    background: #14161c;
    width: 10px;
}

QScrollBar::handle:vertical {
    background: #333844;
    border-radius: 5px;
    min-height: 24px;
}

QTableWidget {
    background-color: #14161c;
    gridline-color: #23262e;
    border: 1px solid #23262e;
}

QHeaderView::section {
    background-color: #1a1d24;
    color: #9aa0ab;
    padding: 6px;
    border: none;
    border-bottom: 1px solid #23262e;
}

QLabel#TickerSymbol {
    font-size: 15px;
    font-weight: 600;
    color: #e6e6e6;
}

QLabel#TickerPrice {
    font-size: 20px;
    font-weight: 700;
}

QLabel#PriceUp {
    color: #4caf6d;
}

QLabel#PriceDown {
    color: #e05a5a;
}

QLabel#PriceFlat {
    color: #9aa0ab;
}

QFrame#NewsCard {
    background-color: #171a21;
    border: 1px solid #23262e;
    border-radius: 8px;
}

QFrame#NewsCard:hover {
    border: 1px solid #ffd166;
}

QLabel#ImportanceVeryHigh {
    color: #ff5c5c;
    font-weight: 700;
}

QLabel#ImportanceHigh {
    color: #ff9f43;
    font-weight: 700;
}

QLabel#ImportanceMedium {
    color: #ffd166;
    font-weight: 600;
}

QLabel#ImportanceLow {
    color: #6bcB77;
    font-weight: 600;
}

QLabel#DirectionBullish {
    color: #4caf6d;
    font-weight: 600;
}

QLabel#DirectionBearish {
    color: #e05a5a;
    font-weight: 600;
}

QLabel#DirectionNeutral {
    color: #9aa0ab;
    font-weight: 600;
}

QLabel#NewsTitle {
    font-size: 14px;
    font-weight: 600;
    color: #f2f2f2;
}

QLabel#NewsMeta {
    color: #7d838f;
    font-size: 11px;
}
"""
