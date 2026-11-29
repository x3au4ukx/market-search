"""HTTP API для поиска товаров."""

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

    Returns:
        Словарь с полем items (список товаров) и source (cache или elasticsearch).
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

    Returns:
        Статус API и подключений к Elasticsearch и Redis.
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
