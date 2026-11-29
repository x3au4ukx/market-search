"""Тесты client-функций Elasticsearch (создание индекса, bulk-индексация)."""

from unittest.mock import MagicMock, patch

from app.config import ES_INDEX
from app.elastic_client import create_index_if_not_exists, get_elastic_client, index_products

# ---------- get_elastic_client ----------


def test_get_elastic_client_constructs_with_es_url(monkeypatch):
    """Client создаётся с URL из конфига."""
    captured = {}

    def fake_es(url):
        captured["url"] = url
        return MagicMock()

    monkeypatch.setattr("app.elastic_client.Elasticsearch", fake_es)
    client = get_elastic_client()
    assert isinstance(client, MagicMock)
    assert captured["url"] == "http://localhost:9200"


# ---------- create_index_if_not_exists ----------


def test_create_index_skips_when_exists():
    """Если индекс уже существует — create не вызывается."""
    client = MagicMock()
    client.indices.exists.return_value = True
    create_index_if_not_exists(client)
    client.indices.exists.assert_called_once_with(index=ES_INDEX)
    client.indices.create.assert_not_called()


def test_create_index_creates_with_mapping_when_absent():
    """Если индекса нет — create вызывается с полным маппингом."""
    client = MagicMock()
    client.indices.exists.return_value = False
    create_index_if_not_exists(client)

    client.indices.create.assert_called_once()
    call_kwargs = client.indices.create.call_args.kwargs
    assert call_kwargs["index"] == ES_INDEX
    mapping = call_kwargs["body"]["mappings"]["properties"]

    expected_types = {
        "source_id": "keyword",
        "title": "text",
        "brand": "keyword",
        "category": "keyword",
        "price": "float",
        "description": "text",
        "rating": "float",
        "stock": "integer",
        "updated_at": "date",
    }
    actual_types = {name: cfg["type"] for name, cfg in mapping.items()}
    assert actual_types == expected_types


# ---------- index_products ----------


def test_index_products_returns_zero_for_empty_list():
    """Пустой список → 0 и без вызовов bulk."""
    client = MagicMock()
    assert index_products(client, []) == 0
    assert client.bulk.call_count == 0


def test_index_products_uses_source_id_as_document_id(sample_products):
    """_id каждого документа равен product.source_id."""
    client = MagicMock()
    with patch("app.elastic_client.helpers.bulk", return_value=(2, [])) as bulk_mock:
        index_products(client, sample_products)

    actions = bulk_mock.call_args.args[1]
    assert [a["_id"] for a in actions] == [1, 2]
    for action in actions:
        assert action["_index"] == ES_INDEX
        assert "_source" in action


def test_index_products_source_serialized(sample_product):
    """_source — это to_dict() товара."""
    client = MagicMock()
    with patch(
        "app.elastic_client.helpers.bulk", return_value=(1, []),
    ) as bulk_mock:
        index_products(client, [sample_product])

    actions = bulk_mock.call_args.args[1]
    assert actions[0]["_source"] == sample_product.to_dict()


def test_index_products_returns_success_count(sample_products):
    """Возвращается количество проиндексированных документов."""
    client = MagicMock()
    with patch("app.elastic_client.helpers.bulk", return_value=(2, [])):
        result = index_products(client, sample_products)
    assert result == 2


def test_index_products_errors_are_not_raised():
    """Ошибки bulk логируются, но функция не падает."""
    client = MagicMock()
    with patch("app.elastic_client.helpers.bulk", return_value=(1, ["error"])):
        assert index_products(client, [MagicMock(source_id=1, to_dict=lambda: {})]) == 1
