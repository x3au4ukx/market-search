"""Тесты кэширования результатов поиска в Redis."""

import json

from app.cache import (
    CACHE_TTL_SECONDS,
    build_cache_key,
    get_cache_client,
    get_cached_results,
    invalidate_search_cache,
    set_cached_results,
)
from tests.conftest import FakeRedis

# ---------- build_cache_key ----------


def test_build_cache_key_prefix():
    """Ключ всегда начинается с 'search:'."""
    key = build_cache_key({"q": "phone"})
    assert key.startswith("search:")


def test_build_cache_key_deterministic():
    """Одинаковые параметры → одинаковый ключ."""
    params = {"query": "phone", "size": 10}
    assert build_cache_key(params) == build_cache_key(params)


def test_build_cache_key_order_independent():
    """Порядок ключей в dict не влияет на результат."""
    a = build_cache_key({"query": "phone", "brand": "Apple"})
    b = build_cache_key({"brand": "Apple", "query": "phone"})
    assert a == b


def test_build_cache_key_distinct_for_different_params():
    """Разные параметры → разные ключи."""
    a = build_cache_key({"query": "phone", "size": 10})
    b = build_cache_key({"query": "phone", "size": 20})
    assert a != b


def test_build_cache_key_distinct_for_none_vs_empty():
    """None и "" — разные значения, разные ключи."""
    a = build_cache_key({"query": None})
    b = build_cache_key({"query": ""})
    assert a != b


# ---------- get_cached_results ----------


def test_get_cached_results_miss(fake_redis):
    """При отсутствии кэша возвращает None."""
    assert get_cached_results(fake_redis, "search:nonexistent") is None


def test_get_cached_results_hit(fake_redis):
    """При наличии кэша возвращает десериализованный список."""
    items = [{"source_id": "1", "title": "X"}]
    fake_redis.values["search:abc"] = json.dumps(items)
    result = get_cached_results(fake_redis, "search:abc")
    assert result == items


# ---------- set_cached_results ----------


def test_set_cached_results_stores_json_with_ttl(fake_redis):
    """set_cached_results сохраняет JSON и передаёт TTL."""
    items = [{"source_id": "1"}]
    set_cached_results(fake_redis, "search:xyz", items)

    key, value, ttl = fake_redis.set_calls[0]
    assert key == "search:xyz"
    assert json.loads(value) == items
    assert ttl == CACHE_TTL_SECONDS


def test_set_then_get_roundtrip(fake_redis):
    """set → get возвращает исходные данные."""
    items = [{"source_id": "1", "title": "Phone"}]
    set_cached_results(fake_redis, "search:rt", items)
    assert get_cached_results(fake_redis, "search:rt") == items


# ---------- invalidate_search_cache ----------


def test_invalidate_search_cache_removes_only_search_keys():
    """Удаляются только ключи с префиксом 'search:'."""
    redis = FakeRedis(values={
        "search:aaa": "1",
        "search:bbb": "2",
        "other:key": "3",
    })
    deleted = invalidate_search_cache(redis)
    assert deleted == 2
    assert "other:key" in redis.values
    assert "search:aaa" not in redis.values
    assert "search:bbb" not in redis.values


def test_invalidate_search_cache_empty(fake_redis):
    """На пустом хранилище возвращает 0 и не падает."""
    assert invalidate_search_cache(fake_redis) == 0


# ---------- get_cache_client ----------


def test_get_cache_client_uses_decode_responses(monkeypatch):
    """get_cache_client устанавливает decode_responses=True."""
    calls = {}

    def fake_from_url(url, **kwargs):
        calls["url"] = url
        calls.update(kwargs)
        return FakeRedis()

    monkeypatch.setattr("redis.Redis.from_url", fake_from_url)
    get_cache_client()
    assert calls.get("decode_responses") is True
