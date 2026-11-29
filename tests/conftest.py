"""Общие фикстуры и тестовые двойники для тестов Market Search."""

import fnmatch
from datetime import UTC, datetime

import pytest

from app.models import Product


class FakeRedis:
    """In-memory двойник redis.Redis для тестов кэша.

    Реализует только те методы, которые использует app.cache и app.api:
    get/set/delete/scan_iter/ping. Поведение match/expire повторяет Redis
    настолько, чтобы проверять контракт вызовов.
    """

    def __init__(self, values=None, *, raises_on_ping=False):
        self.values = dict(values or {})
        self.set_calls = []
        self.raises_on_ping = raises_on_ping

    def get(self, key):
        return self.values.get(key)

    def set(self, key, value, ex=None):
        self.values[key] = value
        self.set_calls.append((key, value, ex))
        return True

    def delete(self, *keys):
        deleted = 0
        for key in keys:
            if key in self.values:
                del self.values[key]
                deleted += 1
        return deleted

    def scan_iter(self, match=None):
        for key in list(self.values):
            if match is None or fnmatch.fnmatch(key, match):
                yield key

    def ping(self):
        if self.raises_on_ping:
            raise ConnectionError("Fake ping failure")
        return True


@pytest.fixture
def sample_product():
    """Один товар с реалистичными значениями."""
    return Product(
        source_id=1,
        title="Test Product",
        brand="TestBrand",
        category="electronics",
        price=499.0,
        description="A test product description",
        rating=4.5,
        stock=10,
        updated_at=datetime(2026, 11, 29, 12, 0, 0, tzinfo=UTC),
    )


@pytest.fixture
def sample_products(sample_product):
    """Список из двух товаров."""
    p2 = Product(
        source_id=2,
        title="Another Product",
        brand=None,
        category="books",
        price=15.99,
        description="",
        rating=0.0,
        stock=0,
        updated_at=sample_product.updated_at,
    )
    return [sample_product, p2]


@pytest.fixture
def fake_redis():
    """Пустой FakeRedis для каждого теста."""
    return FakeRedis()


@pytest.fixture
def es_hits():
    """Фабрика ответов Elasticsearch.

    Пример использования:
        es_hits([{"_source": {"id": 1, "title": "X"}}])
    """
    def _make(payload):
        return {"hits": {"hits": payload}}
    return _make


@pytest.fixture
def product_payload():
    """Товар в формате Elasticsearch _source."""
    return {
        "source_id": "1",
        "title": "iPhone 15",
        "brand": "Apple",
        "category": "smartphones",
        "price": 999.0,
        "description": "Latest iPhone",
        "rating": 4.7,
        "stock": 5,
        "updated_at": "2026-11-29T12:00:00+00:00",
    }
