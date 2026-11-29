"""Тесты модели Product."""

import json
from datetime import datetime

from app.models import Product


def test_to_dict_contains_all_fields(sample_product):
    """to_dict возвращает все поля dataclass."""
    d = sample_product.to_dict()
    expected_fields = {
        "source_id", "title", "brand", "category", "price",
        "description", "rating", "stock", "updated_at",
    }
    assert set(d.keys()) == expected_fields, f"Expected fields {expected_fields}, got {set(d.keys())}"


def test_to_dict_updated_at_is_iso_string(sample_product):
    """updated_at в словаре представлен ISO-строкой."""
    d = sample_product.to_dict()
    assert isinstance(d["updated_at"], str)
    # ISO-строка должна быть валидной и содержать +00:00 (UTC)
    assert "+" in d["updated_at"] or "Z" in d["updated_at"]


def test_to_dict_json_serializable(sample_product):
    """Результат to_dict можно сериализовать в JSON."""
    d = sample_product.to_dict()
    json.dumps(d)  # должен пройти без ошибок


def test_product_equality():
    """Два Product с одинаковыми полями равны."""
    p1 = Product(
        source_id=1, title="T", brand="B", category="C",
        price=10.0, description="D", rating=1.0, stock=1,
        updated_at=datetime(2026, 1, 1, tzinfo=None),
    )
    p2 = Product(
        source_id=1, title="T", brand="B", category="C",
        price=10.0, description="D", rating=1.0, stock=1,
        updated_at=datetime(2026, 1, 1, tzinfo=None),
    )
    assert p1 == p2


def test_product_inequality_different_source_id():
    """Product с разным source_id не равны."""
    p1 = Product(
        source_id=1, title="T", brand="B", category="C",
        price=10.0, description="D", rating=1.0, stock=1,
        updated_at=datetime(2026, 1, 1, tzinfo=None),
    )
    p2 = Product(
        source_id=2, title="T", brand="B", category="C",
        price=10.0, description="D", rating=1.0, stock=1,
        updated_at=datetime(2026, 1, 1, tzinfo=None),
    )
    assert p1 != p2


def test_product_with_none_brand():
    """Product с brand=None корректно сохраняется в to_dict."""
    p = Product(
        source_id=1, title="T", brand=None, category="C",
        price=10.0, description="D", rating=1.0, stock=1,
        updated_at=datetime(2026, 1, 1, tzinfo=None),
    )
    d = p.to_dict()
    assert d["brand"] is None
    assert d["source_id"] == 1

