"""Тесты поиска товаров в Elasticsearch."""

from unittest.mock import MagicMock

import pytest

from app.config import ES_INDEX
from app.search import search_products


@pytest.fixture
def es_client(product_payload):
    """Макет Elasticsearch-клиента с одним документом в ответе."""
    client = MagicMock()
    client.search.return_value = {"hits": {"hits": [{"_source": product_payload}]}}
    return client


def _last_body(client):
    """Возвращает тело последнего запроса search."""
    return client.search.call_args.kwargs["body"]


# ---------- базовые случаи ----------


def test_search_calls_correct_index(es_client):
    """search_products использует индекс из конфига."""
    search_products(es_client)
    assert es_client.search.call_args.kwargs["index"] == ES_INDEX


def test_search_default_size(es_client):
    """По умолчанию size=10."""
    search_products(es_client)
    assert _last_body(es_client)["size"] == 10


def test_search_custom_size(es_client):
    """size пробрасывается в тело запроса."""
    search_products(es_client, size=42)
    assert _last_body(es_client)["size"] == 42


def test_search_returns_sources(es_client, product_payload):
    """Возвращается список _source документов."""
    results = search_products(es_client)
    assert results == [product_payload]


def test_search_empty_hits(es_client):
    """Пустые hits → пустой список."""
    es_client.search.return_value = {"hits": {"hits": []}}
    assert search_products(es_client) == []


# ---------- полнотекстовый запрос ----------


def test_search_no_query_uses_match_all(es_client):
    """Без query_text — match_all."""
    search_products(es_client)
    must = _last_body(es_client)["query"]["bool"]["must"]
    assert must == [{"match_all": {}}]


def test_search_empty_string_uses_match_all(es_client):
    """Пустая строка query_text — match_all."""
    search_products(es_client, query_text="")
    must = _last_body(es_client)["query"]["bool"]["must"]
    assert must == [{"match_all": {}}]


def test_search_query_text_uses_multi_match(es_client):
    """query_text → multi_match по title и description."""
    search_products(es_client, query_text="iphone")
    must = _last_body(es_client)["query"]["bool"]["must"]
    assert must == [{"multi_match": {"query": "iphone", "fields": ["title", "description"]}}]


# ---------- фильтры ----------


def test_search_brand_filter(es_client):
    """brand → term-фильтр."""
    search_products(es_client, brand="Apple")
    filters = _last_body(es_client)["query"]["bool"]["filter"]
    assert {"term": {"brand": "Apple"}} in filters


def test_search_category_filter(es_client):
    """category → term-фильтр."""
    search_products(es_client, category="smartphones")
    filters = _last_body(es_client)["query"]["bool"]["filter"]
    assert {"term": {"category": "smartphones"}} in filters


def test_search_empty_brand_ignored(es_client):
    """Пустая строка brand не добавляет фильтр."""
    search_products(es_client, brand="")
    filters = _last_body(es_client)["query"]["bool"]["filter"]
    assert filters == []


def test_search_price_min_only(es_client):
    """Только min_price → gte."""
    search_products(es_client, min_price=100)
    filters = _last_body(es_client)["query"]["bool"]["filter"]
    assert {"range": {"price": {"gte": 100}}} in filters


def test_search_price_max_only(es_client):
    """Только max_price → lte."""
    search_products(es_client, max_price=500)
    filters = _last_body(es_client)["query"]["bool"]["filter"]
    assert {"range": {"price": {"lte": 500}}} in filters


def test_search_price_range(es_client):
    """min_price и max_price → один range с gte+lte."""
    search_products(es_client, min_price=100, max_price=500)
    filters = _last_body(es_client)["query"]["bool"]["filter"]
    assert {"range": {"price": {"gte": 100, "lte": 500}}} in filters
    assert sum(1 for f in filters if "range" in f and "price" in f["range"]) == 1


def test_search_price_zero_not_ignored(es_client):
    """min_price=0 — валидный фильтр (не None)."""
    search_products(es_client, min_price=0)
    filters = _last_body(es_client)["query"]["bool"]["filter"]
    assert {"range": {"price": {"gte": 0}}} in filters


def test_search_in_stock_true(es_client):
    """in_stock=True → range stock > 0."""
    search_products(es_client, in_stock=True)
    filters = _last_body(es_client)["query"]["bool"]["filter"]
    assert {"range": {"stock": {"gt": 0}}} in filters


def test_search_in_stock_false_ignored(es_client):
    """in_stock=False не добавляет фильтр."""
    search_products(es_client, in_stock=False)
    filters = _last_body(es_client)["query"]["bool"]["filter"]
    assert filters == []


def test_search_in_stock_none_ignored(es_client):
    """in_stock=None не добавляет фильтр."""
    search_products(es_client, in_stock=None)
    filters = _last_body(es_client)["query"]["bool"]["filter"]
    assert filters == []


# ---------- комбинированный запрос ----------


def test_search_all_parameters(es_client):
    """Все параметры одновременно формируют корректное тело."""
    search_products(
        es_client,
        query_text="gaming",
        brand="Asus",
        category="laptops",
        min_price=500,
        max_price=2000,
        in_stock=True,
        size=5,
    )
    body = _last_body(es_client)
    bool_query = body["query"]["bool"]

    assert body["size"] == 5
    assert bool_query["must"] == [
        {"multi_match": {"query": "gaming", "fields": ["title", "description"]}},
    ]
    assert {"term": {"brand": "Asus"}} in bool_query["filter"]
    assert {"term": {"category": "laptops"}} in bool_query["filter"]
    assert {"range": {"price": {"gte": 500, "lte": 2000}}} in bool_query["filter"]
    assert {"range": {"stock": {"gt": 0}}} in bool_query["filter"]
    assert len(bool_query["filter"]) == 4
