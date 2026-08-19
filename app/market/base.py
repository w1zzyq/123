"""
Common data structures for the market-data module.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Optional


@dataclass
class PricePoint:
    symbol: str
    price: float
    timestamp: datetime


@dataclass
class MarketQuote:
    """A quote with rolling % changes. Any change that cannot yet be
    computed (not enough history) is left as None -> GUI renders 'N/A'.
    Never fabricated."""

    symbol: str
    display_name: str
    price: Optional[float]
    updated_at: Optional[datetime]
    change_1m: Optional[float] = None
    change_5m: Optional[float] = None
    change_15m: Optional[float] = None
    change_1h: Optional[float] = None
    change_1d: Optional[float] = None
    error: Optional[str] = None
