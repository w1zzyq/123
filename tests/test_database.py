import pytest

from app.database import db


@pytest.fixture(autouse=True)
def _use_temp_db(tmp_path, monkeypatch):
    temp_db = tmp_path / "test.db"
    monkeypatch.setattr(db, "DB_PATH", temp_db)
    db.init_db()
    yield


@pytest.mark.asyncio
async def test_insert_and_fetch_news_roundtrip():
    news_id = await db.insert_news(
        {
            "url": "https://example.com/a",
            "url_hash": "hash-a",
            "title": "Powell signals rate cut",
            "summary": "Summary text",
            "source": "Reuters",
            "merged_sources": "",
            "category": "central_bank",
            "published_at": "2026-01-01T12:00:00+00:00",
            "fetched_at": "2026-01-01T12:01:00+00:00",
        }
    )
    assert news_id > 0

    rows = await db.fetch_news(limit=10)
    assert len(rows) == 1
    assert rows[0]["title"] == "Powell signals rate cut"


@pytest.mark.asyncio
async def test_insert_news_dedupes_by_url_hash():
    item = {
        "url": "https://example.com/dup",
        "url_hash": "hash-dup",
        "title": "Same story",
        "summary": "",
        "source": "CNBC",
        "merged_sources": "",
        "category": "market_news",
        "published_at": "2026-01-01T12:00:00+00:00",
        "fetched_at": "2026-01-01T12:01:00+00:00",
    }
    id1 = await db.insert_news(item)
    id2 = await db.insert_news(item)
    assert id1 == id2

    rows = await db.fetch_news(limit=10)
    assert len(rows) == 1


@pytest.mark.asyncio
async def test_merge_source_appends_without_duplicating():
    news_id = await db.insert_news(
        {
            "url": "https://example.com/merge",
            "url_hash": "hash-merge",
            "title": "Merged story",
            "summary": "",
            "source": "Reuters",
            "merged_sources": "",
            "category": "market_news",
            "published_at": "2026-01-01T12:00:00+00:00",
            "fetched_at": "2026-01-01T12:01:00+00:00",
        }
    )
    await db.merge_source(news_id, "CNBC")
    await db.merge_source(news_id, "CNBC")  # idempotent
    await db.merge_source(news_id, "Federal Reserve")

    rows = await db.fetch_news(limit=10)
    merged = set(rows[0]["merged_sources"].split("|"))
    assert merged == {"CNBC", "Federal Reserve"}


@pytest.mark.asyncio
async def test_update_ai_analysis_persists_fields():
    news_id = await db.insert_news(
        {
            "url": "https://example.com/ai",
            "url_hash": "hash-ai",
            "title": "AI analyzed story",
            "summary": "",
            "source": "MarketWatch",
            "merged_sources": "",
            "category": "market_news",
            "published_at": "2026-01-01T12:00:00+00:00",
            "fetched_at": "2026-01-01T12:01:00+00:00",
        }
    )
    await db.update_ai_analysis(
        news_id,
        {
            "importance": "VERY_HIGH",
            "direction": "BULLISH",
            "confidence": 0.91,
            "reason": "Surprise CPI miss.",
            "affected_assets": ["XAUUSD", "DXY"],
            "expected_volatility": "VERY_HIGH",
            "ai_status": "DONE",
        },
    )
    rows = await db.fetch_news(limit=10)
    assert rows[0]["importance"] == "VERY_HIGH"
    assert rows[0]["confidence"] == 0.91


@pytest.mark.asyncio
async def test_fetch_news_filters_by_importance():
    for i, importance in enumerate(["HIGH", "LOW"]):
        news_id = await db.insert_news(
            {
                "url": f"https://example.com/{i}",
                "url_hash": f"hash-{i}",
                "title": f"Story {i}",
                "summary": "",
                "source": "Test",
                "merged_sources": "",
                "category": "general",
                "published_at": "2026-01-01T12:00:00+00:00",
                "fetched_at": "2026-01-01T12:01:00+00:00",
            }
        )
        await db.update_ai_analysis(
            news_id,
            {
                "importance": importance,
                "direction": "NEUTRAL",
                "confidence": 0.5,
                "reason": "x",
                "affected_assets": [],
                "expected_volatility": "LOW",
                "ai_status": "DONE",
            },
        )

    high_rows = await db.fetch_news(limit=10, importance="HIGH")
    assert len(high_rows) == 1
    assert high_rows[0]["importance"] == "HIGH"
