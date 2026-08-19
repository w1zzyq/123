from collections import deque
from datetime import datetime, timedelta, timezone

from app.market.manager import MarketDataManager
from app.market.base import PricePoint


def test_compute_changes_returns_none_without_enough_history():
    history = deque()
    now = datetime.now(timezone.utc)
    result = MarketDataManager._compute_changes(history, current_price=2000.0, now=now)
    assert all(v is None for v in result.values())


def test_compute_changes_finds_closest_point_before_window():
    now = datetime.now(timezone.utc)
    history = deque(
        [
            PricePoint("XAUUSD", 1990.0, now - timedelta(minutes=90)),
            PricePoint("XAUUSD", 1995.0, now - timedelta(minutes=10)),
            PricePoint("XAUUSD", 1998.0, now - timedelta(minutes=2)),
        ]
    )
    result = MarketDataManager._compute_changes(history, current_price=2000.0, now=now)

    # 1h window should use the point from 90 min ago (closest <= 1h back... actually
    # none <=1h exists other than the 90min one, since none between 1h and now except 10m/2m)
    assert result["change_1h"] is not None
    expected_1h = (2000.0 - 1990.0) / 1990.0 * 100
    assert abs(result["change_1h"] - round(expected_1h, 3)) < 1e-6

    # 1m window: no point <= 1 minute ago exists, so None
    assert result["change_1m"] is None

    # 5m window: closest point <=5min back is the 10-minute-old one
    assert result["change_5m"] is not None
