"""Модель товара — единый формат данных для всей системы.

Товар проходит путь: парсер -> Celery -> Elasticsearch -> API.
Все слои работают с этим классом, чтобы не было расхождений в полях.
"""

from dataclasses import asdict, dataclass
from datetime import datetime


@dataclass
class Product:
    """Товар из источника.

    Attributes:
        source_id: Идентификатор товара в исходном API. Используется как _id
            документа в Elasticsearch, чтобы повторный парсинг обновлял запись,
            а не создавал дубликат.
        title: Название товара.
        brand: Бренд. Может отсутствовать у части товаров.
        category: Категория товара.
        price: Цена.
        description: Описание.
        rating: Рейтинг (0, если в источнике не указан).
        stock: Остаток на складе.
        updated_at: Момент последнего обновления записи (UTC).
    """

    source_id: int
    title: str
    brand: str | None
    category: str
    price: float
    description: str
    rating: float
    stock: int
    updated_at: datetime

    def to_dict(self) -> dict:
        """Преобразует товар в словарь для индексации и логирования.

        Returns:
            Словарь с полями товара; datetime приведён к ISO-строке,
            чтобы json-сериализация не падала.
        """
        product_dict = asdict(self)
        product_dict["updated_at"] = self.updated_at.isoformat()
        return product_dict
