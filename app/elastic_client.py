"""Работа с Elasticsearch: создание индекса, маппинг, индексация товаров."""

import logging

from elasticsearch import Elasticsearch, helpers

from app.config import ES_INDEX, ES_URL
from app.models import Product

logger = logging.getLogger(__name__)


def get_elastic_client() -> Elasticsearch:
    """Создаёт и возвращает клиент Elasticsearch.

    Returns:
        Клиент, подключённый к адресу из конфига.
    """
    logger.info("Подключаюсь к Elasticsearch по адресу %s", ES_URL)
    return Elasticsearch(ES_URL)


def create_index_if_not_exists(client: Elasticsearch) -> None:
    """Создаёт индекс товаров с явным маппингом, если его ещё нет.

    Явный маппинг нужен, чтобы контролировать типы полей:
    - title/description -> text (полнотекстовый поиск)
    - brand/category -> keyword (фильтры, агрегации)
    - price/rating/stock -> числа
    - source_id -> keyword (точное совпадение)
    - updated_at -> date

    Если индекс уже существует, метод ничего не меняет — существующий
    маппинг не обновляется.

    Args:
        client: Клиент Elasticsearch.
    """
    if client.indices.exists(index=ES_INDEX):
        logger.info("Индекс '%s' уже существует, пропускаю создание", ES_INDEX)
        return

    mapping = {
        "mappings": {
            "properties": {
                "source_id": {"type": "keyword"},
                "title": {"type": "text"},
                "brand": {"type": "keyword"},
                "category": {"type": "keyword"},
                "price": {"type": "float"},
                "description": {"type": "text"},
                "rating": {"type": "float"},
                "stock": {"type": "integer"},
                "updated_at": {"type": "date"},
            }
        }
    }

    client.indices.create(index=ES_INDEX, body=mapping)
    logger.info("Индекс '%s' создан с маппингом", ES_INDEX)


def index_products(client: Elasticsearch, products: list[Product]) -> int:
    """Индексирует товары в Elasticsearch пакетом (bulk).

    Использует source_id как _id документа: повторная индексация
    того же товара обновит запись, а не создаст дубликат.

    Ошибки отдельных документов логируются, но не прерывают индексацию
    остальных (bulk вызывается с raise_on_error=False).

    Args:
        client: Клиент Elasticsearch.
        products: Список товаров для индексации.

    Returns:
        Количество успешно проиндексированных документов (0 для пустого
        списка).
    """
    if not products:
        logger.warning("Список товаров пуст, индексировать нечего")
        return 0

    actions = [
        {
            "_index": ES_INDEX,
            "_id": product.source_id,
            "_source": product.to_dict(),
        }
        for product in products
    ]

    success_count, errors = helpers.bulk(client, actions, raise_on_error=False)

    if errors:
        logger.error("Ошибки при индексации: %s", errors)

    logger.info("Проиндексировано товаров: %s из %s", success_count, len(products))
    return success_count
