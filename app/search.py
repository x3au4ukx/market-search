"""Поиск товаров в Elasticsearch с полнотекстовым запросом и фильтрами."""

import logging

from elasticsearch import Elasticsearch

from app.config import ES_INDEX

logger = logging.getLogger(__name__)


def search_products(
    client: Elasticsearch,
    query_text: str | None = None,
    brand: str | None = None,
    category: str | None = None,
    min_price: float | None = None,
    max_price: float | None = None,
    in_stock: bool | None = None,
    size: int = 10,
) -> list[dict]:
    """Ищет товары по тексту и фильтрам.

    Текстовый запрос выполняется в query context (влияет на релевантность),
    фильтры — в filter context (быстрее, кэшируются, не влияют на _score).

    Пустые строки в brand/category и in_stock=False/None фильтры не добавляют;
    ценовой диапазон формируется, если задан хотя бы один край.
    При пустом query_text используется match_all.

    Args:
        client: Клиент Elasticsearch.
        query_text: Строка для полнотекстового поиска по title и description.
        brand: Фильтр по точному бренду.
        category: Фильтр по точной категории.
        min_price: Минимальная цена (включительно).
        max_price: Максимальная цена (включительно).
        in_stock: Если True — только товары с stock > 0.
        size: Сколько результатов вернуть.

    Returns:
        Список словарей с полями товара (из _source). Пустой список, если
        совпадений нет.

    Raises:
        elasticsearch.ElasticsearchError: При ошибке запроса к Elasticsearch
            (например, если индекс не существует).
    """
    filter_clauses = []

    if brand:
        filter_clauses.append({"term": {"brand": brand}})
    if category:
        filter_clauses.append({"term": {"category": category}})
    if min_price is not None or max_price is not None:
        price_range = {}
        if min_price is not None:
            price_range["gte"] = min_price
        if max_price is not None:
            price_range["lte"] = max_price
        filter_clauses.append({"range": {"price": price_range}})
    if in_stock:
        filter_clauses.append({"range": {"stock": {"gt": 0}}})

    bool_query = {"filter": filter_clauses}

    if query_text:
        bool_query["must"] = [
            {
                "multi_match": {
                    "query": query_text,
                    "fields": ["title", "description"],
                }
            }
        ]
    else:
        bool_query["must"] = [{"match_all": {}}]

    search_body = {
        "query": {"bool": bool_query},
        "size": size,
    }

    logger.info("Выполняю поиск: query=%r, фильтры=%s", query_text, filter_clauses)
    response = client.search(index=ES_INDEX, body=search_body)

    hits = response["hits"]["hits"]
    logger.info("Найдено результатов: %s", len(hits))
    return [hit["_source"] for hit in hits]
