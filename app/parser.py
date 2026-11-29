"""Парсер товаров из открытого API DummyJSON.

Источник выбран намеренно: публичный тестовый API без антибота и авторизации.
Интерфейс функции fetch_products() не зависит от источника — если понадобится
другой API, меняется только тело функции, а остальная система не трогается.
"""

import logging
from datetime import UTC, datetime

import requests

from app.models import Product

logger = logging.getLogger(__name__)

DUMMYJSON_URL = "https://dummyjson.com/products"


def fetch_products(limit: int = 100) -> list[Product]:
    """Загружает товары из DummyJSON и преобразует их в список Product.

    Отсутствующие поля источника заполняются значениями по умолчанию:
    description -> "", rating -> 0, stock -> 0; brand остаётся None.
    Поле updated_at заполняется текущим моментом (UTC) на момент парсинга.

    Args:
        limit: Сколько товаров запросить у API.

    Returns:
        Список товаров в едином формате модели Product.

    Raises:
        requests.HTTPError: Если источник вернул статус 4xx или 5xx.
        requests.RequestException: При сетевой ошибке или таймауте.
    """
    logger.info("Загружаю товары из %s (limit=%s)", DUMMYJSON_URL, limit)
    response = requests.get(DUMMYJSON_URL, params={"limit": limit}, timeout=10)
    response.raise_for_status()
    response_payload = response.json()

    parsed_at = datetime.now(UTC)
    products: list[Product] = []

    for product_item in response_payload["products"]:
        products.append(
            Product(
                source_id=product_item["id"],
                title=product_item["title"],
                brand=product_item.get("brand"),
                category=product_item["category"],
                price=float(product_item["price"]),
                description=product_item.get("description", ""),
                rating=float(product_item.get("rating", 0)),
                stock=int(product_item.get("stock", 0)),
                updated_at=parsed_at,
            )
        )

    logger.info("Успешно разобрано товаров: %s", len(products))
    return products


if __name__ == "__main__":
    # Ручная проверка парсера без Celery и Elasticsearch.
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(message)s",
    )
    parsed_products = fetch_products(limit=5)
    for product in parsed_products:
        print(product.to_dict())
