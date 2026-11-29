"""HTTP API для поиска товаров.

Приложение FastAPI создаётся на уровне модуля (экспортируется как `api`),
клиенты Elasticsearch и Redis инициализируются один раз при старте.

Эндпоинты:
    GET /search — поиск товаров с кэшированием результата в Redis.
    GET /health — проверка доступности Elasticsearch и Redis-кэша.
"""

import logging

from elasticsearch import Elasticsearch
from fastapi import FastAPI, Query

from app.cache import (
    build_cache_key,
    get_cache_client,
    get_cached_results,
    set_cached_results,
)
from app.elastic_client import get_elastic_client
from app.search import search_products

logger = logging.getLogger(__name__)

api = FastAPI(title="Market Search API", version="1.0.0")

# Клиенты создаём один раз при старте приложения.
elastic_client: Elasticsearch = get_elastic_client()
cache_client = get_cache_client()


@api.get("/search")
def search_endpoint(
    query: str | None = Query(default=None, description="Текст для полнотекстового поиска"),
    brand: str | None = Query(default=None, description="Фильтр по бренду"),
    category: str | None = Query(default=None, description="Фильтр по категории"),
    min_price: float | None = Query(default=None, ge=0, description="Минимальная цена"),
    max_price: float | None = Query(default=None, ge=0, description="Максимальная цена"),
    in_stock: bool | None = Query(default=None, description="Только товары в наличии"),
    size: int = Query(default=10, ge=1, le=100, description="Количество результатов"),
) -> dict:
    """Ищет товары с кэшированием результатов в Redis.

    Сначала проверяет кэш. Если результатов нет — идёт в Elasticsearch
    и сохраняет ответ в кэш на CACHE_TTL_SECONDS секунд.

    Args:
        query: Текст для полнотекстового поиска по title и description.
        brand: Точный фильтр по бренду.
        category: Точный фильтр по категории.
        min_price: Минимальная цена (включительно, >= 0).
        max_price: Максимальная цена (включительно, >= 0).
        in_stock: Если True — только товары с stock > 0.
        size: Количество результатов (1..100, по умолчанию 10).

    Returns:
        Словарь с полями:
        - items — список товаров (из кэша или из Elasticsearch);
        - source — "cache" при попадании в кэш, "elasticsearch" при запросе
          к Elasticsearch.

    Note:
        Параметры сериализуются в JSON для построения ключа кэша, поэтому
        разные комбинации параметров имеют разные записи кэша.
    """
    search_params = {
        "query": query,
        "brand": brand,
        "category": category,
        "min_price": min_price,
        "max_price": max_price,
        "in_stock": in_stock,
        "size": size,
    }
    cache_key = build_cache_key(search_params)

    cached_results = get_cached_results(cache_client, cache_key)
    if cached_results is not None:
        return {"items": cached_results, "source": "cache"}

    results = search_products(
        elastic_client,
        query_text=query,
        brand=brand,
        category=category,
        min_price=min_price,
        max_price=max_price,
        in_stock=in_stock,
        size=size,
    )
    set_cached_results(cache_client, cache_key, results)
    return {"items": results, "source": "elasticsearch"}


@api.get("/health")
def health_endpoint() -> dict:
    """Проверка живости API и его зависимостей.

    Возвращает статус приложения и результаты ping-запросов к Elasticsearch
    и Redis-кэшу. Ошибка подключения к одному из сервисов не приводит к 5xx —
    статус возвращается всегда, а состояние зависимостей отражено в полях.

    Returns:
        Словарь с полями:
        - status — "ok" если приложение отвечает;
        - elasticsearch — True/False по ping к Elasticsearch;
        - redis_cache — True/False по ping к Redis-кэшу.
    """
    elastic_healthy = elastic_client.ping()
    try:
        cache_client.ping()
        cache_healthy = True
    except Exception:
        cache_healthy = False

    return {
        "status": "ok",
        "elasticsearch": elastic_healthy,
        "redis_cache": cache_healthy,
    }
