import pytest

from app.ai.analyzer import _validate, FALLBACK_ANALYSIS, analyze_news_item


def test_validate_accepts_well_formed_analysis():
    raw = {
        "importance": "high",
        "direction": "bullish",
        "confidence": 1.4,  # out of range, should be clamped
        "reason": "CPI came in hot.",
        "affected_assets": ["XAUUSD", "DXY"],
        "expected_volatility": "high",
    }
    result = _validate(raw)
    assert result is not None
    assert result["importance"] == "HIGH"
    assert result["direction"] == "BULLISH"
    assert result["confidence"] == 1.0  # clamped
    assert result["ai_status"] == "DONE"


def test_validate_rejects_invalid_enum():
    raw = {
        "importance": "SUPER_HIGH",  # invalid
        "direction": "BULLISH",
        "confidence": 0.5,
        "reason": "x",
        "affected_assets": [],
        "expected_volatility": "LOW",
    }
    assert _validate(raw) is None


def test_validate_rejects_missing_fields():
    assert _validate({"importance": "HIGH"}) is None


@pytest.mark.asyncio
async def test_analyze_news_item_falls_back_without_api_keys(monkeypatch):
    import app.ai.analyzer as analyzer_module

    monkeypatch.setattr(analyzer_module.secrets, "anthropic_api_key", "", raising=False)
    monkeypatch.setattr(analyzer_module.secrets, "openai_api_key", "", raising=False)

    result = await analyze_news_item(
        title="Test headline",
        summary="Test summary",
        published_at="2026-01-01T00:00:00+00:00",
        source="Test Source",
        category="general",
    )
    assert result["ai_status"] == "AI_UNAVAILABLE"
    assert result["importance"] == FALLBACK_ANALYSIS["importance"]
