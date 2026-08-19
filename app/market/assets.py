"""
Declarative list of assets the app tracks, and which provider/config to
use for each. Adding a new asset is a matter of adding one entry here —
no other module needs to change (this is what satisfies the "modular,
easy to add/replace sources" requirement for market data, since XAUUSD,
DXY, US10Y etc. all share the same two provider adapters rather than
needing one bespoke file each).
"""
from __future__ import annotations

# provider: "alphavantage" | "fred"
TRACKED_ASSETS = [
    {
        "symbol": "XAUUSD",
        "display_name": "Gold (XAU/USD)",
        "provider": "alphavantage",
        "av_kind": "fx",
        "from_currency": "XAU",
        "to_currency": "USD",
    },
    {
        "symbol": "XAGUSD",
        "display_name": "Silver (XAG/USD)",
        "provider": "alphavantage",
        "av_kind": "fx",
        "from_currency": "XAG",
        "to_currency": "USD",
    },
    {
        "symbol": "EURUSD",
        "display_name": "EUR/USD",
        "provider": "alphavantage",
        "av_kind": "fx",
        "from_currency": "EUR",
        "to_currency": "USD",
    },
    {
        "symbol": "USDJPY",
        "display_name": "USD/JPY",
        "provider": "alphavantage",
        "av_kind": "fx",
        "from_currency": "USD",
        "to_currency": "JPY",
    },
    {
        "symbol": "US10Y",
        "display_name": "US 10Y Treasury Yield",
        "provider": "fred",
        "fred_series_id": "DGS10",
    },
    {
        "symbol": "DXY",
        "display_name": "US Dollar Index (proxy)",
        "provider": "fred",
        # FRED does not publish the ICE DXY directly under a free series;
        # DTWEXBGS (Trade Weighted U.S. Dollar Index: Broad, Goods) is the
        # closest legally-accessible free proxy. This is disclosed in the
        # GUI tooltip and the README, not silently substituted.
        "fred_series_id": "DTWEXBGS",
    },
    {
        "symbol": "WTI_OIL",
        "display_name": "Crude Oil (WTI)",
        "provider": "fred",
        "fred_series_id": "DCOILWTICO",
    },
    {
        "symbol": "SPY",
        "display_name": "S&P 500 (SPY ETF proxy)",
        "provider": "alphavantage",
        "av_kind": "quote",
        "av_symbol": "SPY",
    },
    {
        "symbol": "QQQ",
        "display_name": "Nasdaq 100 (QQQ ETF proxy)",
        "provider": "alphavantage",
        "av_kind": "quote",
        "av_symbol": "QQQ",
    },
]
