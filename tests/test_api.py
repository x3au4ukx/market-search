"""Тесты FastAPI-эндпоинтов /search и /health."""

import json
from unittest.mock import MagicMock

from fastapi.testclient import TestClient

from app.api import api as app
from tests.conftest import FakeRedis

# ---------- фикстуры ----------


def _make_mock_clients():
    """Возвращает пару моков для ES-клиента и FakeRedis."""
    es = MagicMock()
    es.ping.return_value = True
    return es, FakeRedis()


# ---------- GET /search ----------


def test_search_cache_hit_returns_from_redis():
    """При кэш-хите отдаём данные из Redis без вызова ES."""
    es, cache = _make_mock_clients()
    items = [{"source_id": "1", "title": "Cached"}]
    # Подменяем клиенты в модуле
    import app.api as api_module
    api_module.elastic_client = es
    api_module.cache_client = cache

    # Предзаполняем кэш под дефолтный ключ поиска (без параметров)
    from app.cache import build_cache_key
    params = {
        "query": None, "brand": None, "category": None,
        "min_price": None, "max_price": None, "in_stock": None, "size": 10,
    }
    key = build_cache_key(params)
    cache.values[key] = json.dumps(items)

    client = TestClient(app)
    resp = client.get("/search")

    assert resp.status_code == 200
    data = resp.json()
    assert data["source"] == "cache"
    assert data["items"] == items
    # search_products НЕ должен вызываться
    es.search.assert_not_called()


def test_search_cache_miss_queries_elasticsearch():
    """При кэш-промахе идёт в ES и кэширует ответ."""
    es, cache = _make_mock_clients()
    import app.api as api_module
    api_module.elastic_client = es
    api_module.cache_client = cache

    search_result = [{"source_id": "1", "title": "ES Item"}]
    es.search.return_value = {"hits": {"hits": [{"_source": d} for d in search_result]}}

    client = TestClient(app)
    resp = client.get("/search")

    assert resp.status_code == 200
    data = resp.json()
    assert data["source"] == "elasticsearch"
    assert data["items"] == search_result
    # Результат должен быть в кэше
    key = cache.set_calls[0][0]
    assert key.startswith("search:")
    assert json.loads(cache.values[key]) == search_result


def test_search_passes_params_to_elasticsearch():
    """Параметры эндпоинта пробрасываются в search_products."""
    es, cache = _make_mock_clients()
    import app.api as api_module
    api_module.elastic_client = es
    api_module.cache_client = cache
    es.search.return_value = {"hits": {"hits": []}}

    client = TestClient(app)
    client.get(
        "/search",
        params={
            "query": "iphone",
            "brand": "Apple",
            "min_price": 500,
            "max_price": 2000,
            "in_stock": "true",
            "size": 5,
        },
    )

    call_kwargs = es.search.call_args.kwargs
    body = call_kwargs["body"]["query"]["bool"]
    assert body["must"] == [
        {"multi_match": {"query": "iphone", "fields": ["title", "description"]}},
    ]
    assert {"term": {"brand": "Apple"}} in body["filter"]
    assert {"range": {"price": {"gte": 500, "lte": 2000}}} in body["filter"]
    assert {"range": {"stock": {"gt": 0}}} in body["filter"]


# ---------- валидация параметров ----------


def test_search_rejects_size_zero():
    """size=0 → 422."""
    client = TestClient(app)
    resp = client.get("/search", params={"size": 0})
    assert resp.status_code == 422


def test_search_rejects_size_101():
    """size=101 → 422."""
    client = TestClient(app)
    resp = client.get("/search", params={"size": 101})
    assert resp.status_code == 422


def test_search_rejects_negative_min_price():
    """min_price < 0 → 422."""
    client = TestClient(app)
    resp = client.get("/search", params={"min_price": -1})
    assert resp.status_code == 422


# ---------- GET /health ----------


def test_health_all_healthy():
    """Оба сервиса доступны → elasticsearch и redis_cache True."""
    es, cache = _make_mock_clients()
    import app.api as api_module
    api_module.elastic_client = es
    api_module.cache_client = cache

    client = TestClient(app)
    resp = client.get("/health")

    assert resp.status_code == 200
    data = resp.json()
    assert data["status"] == "ok"
    assert data["elasticsearch"] is True
    assert data["redis_cache"] is True


def test_health_elasticsearch_down():
    """ES недоступен → elasticsearch: False, status всё равно ok."""
    es, cache = _make_mock_clients()
    import app.api as api_module
    api_module.elastic_client = es
    api_module.cache_client = cache
    es.ping.return_value = False

    client = TestClient(app)
    resp = client.get("/health")

    assert resp.status_code == 200
    data = resp.json()
    assert data["status"] == "ok"
    assert data["elasticsearch"] is False
    assert data["redis_cache"] is True


def test_health_redis_down():
    """Redis недоступен → redis_cache: False, status всё равно ok."""
    es, cache = _make_mock_clients()
    import app.api as api_module
    api_module.elastic_client = es
    api_module.cache_client = cache
    cache.raises_on_ping = True

    client = TestClient(app)
    resp = client.get("/health")

    assert resp.status_code == 200
    data = resp.json()
    assert data["status"] == "ok"
    assert data["elasticsearch"] is True
    assert data["redis_cache"] is False
