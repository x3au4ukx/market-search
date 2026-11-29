"""Celery-задачи: парсинг и индексация товаров."""

import logging

from app.cache import get_cache_client, invalidate_search_cache
from app.celery_app import celery_app
from app.elastic_client import (
    create_index_if_not_exists,
    get_elastic_client,
    index_products,
)
from app.parser import fetch_products

logger = logging.getLogger(__name__)


@celery_app.task(
    bind=True,
    max_retries=3,
    default_retry_delay=10,
    ignore_result=True,
)
def parse_and_index_products(self, limit: int = 100) -> dict:
    """Парсит товары из источника и индексирует их в Elasticsearch.

    Задача идемпотентна: повторный запуск обновляет существующие документы
    (благодаря _id = source_id), а не создаёт дубликаты.

    Args:
        limit: Сколько товаров запросить у источника.

    Returns:
        Словарь с результатом: количество проиндексированных товаров.

    Raises:
        self.retry: При сетевой ошибке или ошибке Elasticsearch —
            задача будет повторена до max_retries раз.
    """
    logger.info("Задача parse_and_index_products запущена (limit=%s)", limit)

    try:
        client = get_elastic_client()
        create_index_if_not_exists(client)

        products = fetch_products(limit=limit)
        indexed_count = index_products(client, products)

        cache_client = get_cache_client()
        invalidate_search_cache(cache_client)

        result = {
            "status": "success",
            "indexed": indexed_count,
            "total_fetched": len(products),
        }
        logger.info("Задача завершена: %s", result)
        return result

    except Exception as error:
        logger.error("Ошибка в задаче: %s", error, exc_info=True)
        raise self.retry(exc=error) from error
