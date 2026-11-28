"""Celery-задачи: парсинг и индексация товаров."""

import logging

from app.celery_app import celery_app
from app.elastic_client import (
    get_elastic_client,
    create_index_if_not_exists,
    index_products,
)
from app.parser import fetch_products

logger = logging.getLogger(__name__)


@celery_app.task(
    bind=True,
    max_retries=3,
    default_retry_delay=10,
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

        result = {
            "status": "success",
            "indexed": indexed_count,
            "total_fetched": len(products),
        }
        logger.info("Задача завершена: %s", result)
        return result

    except Exception as error:
        logger.error("Ошибка в задаче: %s", error, exc_info=True)
        # self.retry выбрасывает исключение Retry — задача вернётся в очередь
        # и будет выполнена повторно через default_retry_delay секунд.
        raise self.retry(exc=error)