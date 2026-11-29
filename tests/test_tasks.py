"""Тесты Celery-задачи parse_and_index_products."""

from unittest.mock import MagicMock

import pytest

import app.tasks as tasks_module


def _run_task(limit=100):
    """Вызывает задачу без bind (run напрямую)."""
    return tasks_module.parse_and_index_products.run(limit=limit)


@pytest.fixture
def task_deps(monkeypatch):
    """Подменяет все зависимости задачи на моки."""
    deps = {
        "client": MagicMock(name="elastic_client"),
        "cache_client": MagicMock(name="cache_client"),
        "products": [MagicMock(name="p1")],
        "indexed_count": 1,
        "create": MagicMock(name="create_index"),
        "index": MagicMock(name="index_products", return_value=1),
        "fetch": MagicMock(name="fetch_products"),
        "get_elastic": MagicMock(return_value=None),
        "get_cache": MagicMock(return_value=None),
        "invalidate": MagicMock(name="invalidate"),
    }
    deps["get_elastic"] = MagicMock(return_value=deps["client"])
    deps["get_cache"] = MagicMock(return_value=deps["cache_client"])
    deps["fetch"] = MagicMock(return_value=deps["products"])

    monkeypatch.setattr(tasks_module, "get_elastic_client", deps["get_elastic"])
    monkeypatch.setattr(tasks_module, "create_index_if_not_exists", deps["create"])
    monkeypatch.setattr(tasks_module, "fetch_products", deps["fetch"])
    monkeypatch.setattr(tasks_module, "index_products", deps["index"])
    monkeypatch.setattr(tasks_module, "get_cache_client", deps["get_cache"])
    monkeypatch.setattr(tasks_module, "invalidate_search_cache", deps["invalidate"])
    return deps


def test_task_success_returns_result(task_deps):
    """Успешный путь возвращает status/indexed/total_fetched."""
    result = _run_task(limit=50)

    assert result == {"status": "success", "indexed": 1, "total_fetched": 1}
    task_deps["get_elastic"].assert_called_once_with()
    task_deps["create"].assert_called_once_with(task_deps["client"])
    task_deps["fetch"].assert_called_once_with(limit=50)
    task_deps["index"].assert_called_once_with(task_deps["client"], task_deps["products"])
    task_deps["get_cache"].assert_called_once_with()
    task_deps["invalidate"].assert_called_once_with(task_deps["cache_client"])


def test_task_call_order(task_deps):
    """Операции выполняются в правильном порядке."""
    order = []
    task_deps["create"].side_effect = lambda c: order.append("create")
    task_deps["fetch"].side_effect = lambda limit: order.append("fetch") or task_deps["products"]
    task_deps["index"].side_effect = lambda c, p: order.append("index") or 1
    task_deps["invalidate"].side_effect = lambda c: order.append("invalidate") or 0

    _run_task(limit=10)

    assert order == ["create", "fetch", "index", "invalidate"]


def test_task_invalidates_cache_after_indexing(task_deps):
    """Инвалидация вызывается после индексации."""
    events = []
    task_deps["index"].side_effect = lambda c, p: events.append("index") or 1
    task_deps["invalidate"].side_effect = lambda c: events.append("invalidate") or 0

    _run_task()

    assert events.index("index") < events.index("invalidate")


def test_task_retry_on_fetch_error(monkeypatch, task_deps):
    """Ошибка fetch → задача ретраится с исходным исключением."""
    original_error = RuntimeError("source down")
    task_deps["fetch"].side_effect = original_error

    retry_mock = MagicMock(side_effect=RuntimeError("retry"))
    monkeypatch.setattr(
        tasks_module.parse_and_index_products, "retry", retry_mock,
    )
    with pytest.raises(RuntimeError, match="retry"):
        _run_task(limit=7)

    retry_mock.assert_called_once()
    _, kwargs = retry_mock.call_args
    assert kwargs["exc"] is original_error


def test_task_retry_on_index_error(monkeypatch, task_deps):
    """Ошибка индексирования → ретрай."""
    task_deps["index"].side_effect = ValueError("bulk failed")

    retry_mock = MagicMock(side_effect=ValueError("retry"))
    monkeypatch.setattr(
        tasks_module.parse_and_index_products, "retry", retry_mock,
    )
    with pytest.raises(ValueError, match="retry"):
        _run_task()

    assert retry_mock.call_args.kwargs["exc"].args == ("bulk failed",)


def test_task_retry_on_invalidate_error(monkeypatch, task_deps):
    """Ошибка инвалидации → ретрай (чтобы попробовать позже)."""
    task_deps["invalidate"].side_effect = ConnectionError("redis down")

    retry_mock = MagicMock(side_effect=ConnectionError("retry"))
    monkeypatch.setattr(
        tasks_module.parse_and_index_products, "retry", retry_mock,
    )
    with pytest.raises(ConnectionError, match="retry"):
        _run_task()

    retry_mock.assert_called_once()
