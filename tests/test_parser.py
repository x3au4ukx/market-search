"""Тесты парсера (mock requests)."""

from unittest.mock import patch

import pytest
import requests

from app.models import Product
from app.parser import fetch_products


class FakeResponse:
    """Минимальный двойник requests.Response."""

    def __init__(self, payload=None, raise_error=None):
        self._payload = payload or {}
        self._raise_error = raise_error

    def raise_for_status(self):
        if self._raise_error is not None:
            raise self._raise_error

    def json(self):
        return self._payload


def _make_payload(products=None):
    """Формирует JSON-ответ DummyJSON."""
    if products is None:
        products = [{
            "id": 1, "title": "Test", "brand": "TestBrand",
            "category": "electronics", "price": 499,
            "description": "Desc", "rating": 4.5, "stock": 10,
        }]
    return {"products": products}


def test_fetch_products_maps_fields(sample_product):
    """Поля товара из JSON корректно отображаются в Product."""
    payload = _make_payload([{
        "id": 1, "title": "Test", "brand": "TestBrand",
        "category": "electronics", "price": 499,
        "description": "Desc", "rating": 4.5, "stock": 10,
    }])
    with patch("app.parser.requests.get") as mock_get:
        mock_get.return_value = FakeResponse(payload)
        result = fetch_products(limit=5)

    assert len(result) == 1
    p = result[0]
    assert isinstance(p, Product)
    assert p.source_id == 1
    assert p.title == "Test"
    assert p.brand == "TestBrand"
    assert p.category == "electronics"
    assert p.price == 499.0
    assert p.description == "Desc"
    assert p.rating == 4.5
    assert p.stock == 10


def test_fetch_products_applies_defaults():
    """Отсутствующие поля заполняются значениями по умолчанию."""
    payload = _make_payload([{
        "id": 1, "title": "Test", "category": "electronics", "price": 100,
    }])
    with patch("app.parser.requests.get") as mock_get:
        mock_get.return_value = FakeResponse(payload)
        result = fetch_products(limit=1)

    p = result[0]
    assert p.brand is None
    assert p.description == ""
    assert p.rating == 0.0
    assert p.stock == 0


def test_fetch_products_requests_limit_and_timeout():
    """Проверяем, что URL и параметры запроса корректны."""
    with patch("app.parser.requests.get") as mock_get:
        mock_get.return_value = FakeResponse(_make_payload())
        fetch_products(limit=42)

    call_args = mock_get.call_args
    assert call_args[0][0] == "https://dummyjson.com/products"
    assert call_args[1]["params"] == {"limit": 42}
    assert call_args[1]["timeout"] == 10


def test_fetch_products_raises_http_error():
    """HTTPError источника пробрасывается наружу."""
    with patch("app.parser.requests.get") as mock_get:
        mock_get.return_value = FakeResponse(
            raise_error=requests.HTTPError("404 Not Found"),
        )
        with pytest.raises(requests.HTTPError):
            fetch_products(limit=1)


def test_fetch_products_raises_network_error():
    """Сетевая ошибка пробрасывается наружу."""
    with patch("app.parser.requests.get") as mock_get:
        mock_get.side_effect = requests.ConnectionError("no network")
        with pytest.raises(requests.ConnectionError):
            fetch_products(limit=1)


def test_fetch_products_empty_list():
    """Пустой список товаров отдаёт пустой список."""
    with patch("app.parser.requests.get") as mock_get:
        mock_get.return_value = FakeResponse(_make_payload([]))
        result = fetch_products(limit=10)

    assert result == []


def test_fetch_products_all_products_share_parsed_at():
    """Все продукты получают одинаковое updated_at."""
    payload = _make_payload([
        {"id": 1, "title": "A", "category": "a", "price": 10},
        {"id": 2, "title": "B", "category": "b", "price": 20},
    ])
    with patch("app.parser.requests.get") as mock_get:
        mock_get.return_value = FakeResponse(payload)
        result = fetch_products(limit=2)

    assert result[0].updated_at == result[1].updated_at


def test_fetch_products_price_converted_to_float():
    """price всегда float, даже если источник возвращает int."""
    payload = _make_payload([{
        "id": 1, "title": "X", "category": "a",
        "price": 100,  # int
    }])
    with patch("app.parser.requests.get") as mock_get:
        mock_get.return_value = FakeResponse(payload)
        result = fetch_products(limit=1)

    assert isinstance(result[0].price, float)
    assert result[0].price == 100.0
