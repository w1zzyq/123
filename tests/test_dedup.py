from datetime import datetime, timezone

from app.news.aggregator import _titles_similar
from app.news.base import RawNewsItem


def test_url_hash_ignores_query_params():
    a = RawNewsItem(
        title="Fed holds rates steady",
        url="https://example.com/news/fed-holds-rates?utm_source=twitter",
        source="Example",
        published_at=datetime.now(timezone.utc),
    )
    b = RawNewsItem(
        title="Fed holds rates steady",
        url="https://example.com/news/fed-holds-rates?utm_source=facebook",
        source="Example2",
        published_at=datetime.now(timezone.utc),
    )
    assert a.url_hash() == b.url_hash()


def test_titles_similar_detects_near_duplicates():
    t1 = "Fed holds interest rates steady, signals caution on inflation"
    t2 = "Fed holds interest rates steady, signals caution over inflation"
    assert _titles_similar(t1, t2) is True


def test_titles_similar_rejects_unrelated_titles():
    t1 = "Fed holds interest rates steady"
    t2 = "China exports rose 3% in July"
    assert _titles_similar(t1, t2) is False
