"""Кэширование результатов поиска в Redis.

Кэш использует отдельную базу Redis (DB 2), чтобы не смешивать данные
с брокером Celery (DB 0) и backend результатов Celery (DB 1).
Ключи кэша имеют префикс "search:", записи живут CACHE_TTL_SECONDS секунд
и удаляются целиком после переиндексации (invalidate_search_cache).
"""

import hashlib
import json
import logging

import redis

from app.config import REDIS_URL

logger = logging.getLogger(__name__)

CACHE_REDIS_URL = REDIS_URL.replace("/0", "/2")
CACHE_TTL_SECONDS = 60


def get_cache_client() -> redis.Redis:
    """Создаёт и возвращает клиент Redis для кэша.

    Returns:
        Клиент Redis, подключённый к базе кэша (DB 2), со строковым
        декодированием ответов (decode_responses=True).
    """
    return redis.Redis.from_url(CACHE_REDIS_URL, decode_responses=True)


def build_cache_key(search_params: dict) -> str:
    """Строит ключ кэша из параметров поиска.

    Параметры сериализуются в JSON и хэшируются, чтобы ключ был
    коротким и не зависел от порядка аргументов.

    Args:
        search_params: Словарь с параметрами поиска.

    Returns:
        Строковый ключ вида "search:<hash>".
    """
    serialized_params = json.dumps(search_params, sort_keys=True)
    params_hash = hashlib.md5(serialized_params.encode("utf-8")).hexdigest()
    return f"search:{params_hash}"


def get_cached_results(cache_client: redis.Redis, cache_key: str) -> list[dict] | None:
    """Возвращает закэшированные результаты поиска или None, если кэша нет.

    Args:
        cache_client: Клиент Redis.
        cache_key: Ключ кэша.

    Returns:
        Список товаров из кэша или None.
    """
    cached_payload = cache_client.get(cache_key)
    if cached_payload is None:
        return None
    logger.info("Кэш найден для ключа %s", cache_key)
    return json.loads(cached_payload)


def set_cached_results(cache_client: redis.Redis, cache_key: str, results: list[dict]) -> None:
    """Сохраняет результаты поиска в кэш с TTL.

    Args:
        cache_client: Клиент Redis.
        cache_key: Ключ кэша.
        results: Список товаров для кэширования.
    """
    cache_client.set(cache_key, json.dumps(results), ex=CACHE_TTL_SECONDS)
    logger.info("Результаты сохранены в кэш под ключом %s", cache_key)


def invalidate_search_cache(cache_client: redis.Redis) -> int:
    """Удаляет все ключи кэша поиска.

    Вызывается после индексации новых товаров, чтобы пользователи
    не видели устаревшие результаты.

    Args:
        cache_client: Клиент Redis.

    Returns:
        Количество удалённых ключей.
    """
    deleted_count = 0
    for cache_key in cache_client.scan_iter(match="search:*"):
        cache_client.delete(cache_key)
        deleted_count += 1
    logger.info("Инвалидировано ключей кэша: %s", deleted_count)
    return deleted_count
