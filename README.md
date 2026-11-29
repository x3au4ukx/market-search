# Market Search

Сервис для загрузки товаров из DummyJSON, индексации в Elasticsearch и полнотекстового поиска через FastAPI. Парсинг и переиндексация выполняются асинхронно через Celery, результаты поиска кэшируются в Redis.

## Архитектура

```
DummyJSON API
     │
     ▼
app.parser.fetch_products()
     │
     ▼
Celery task: parse_and_index_products  ──► Elasticsearch (индекс products)
     │                                          ▲
     │                                          │
     ├──► Redis DB 1: Celery result backend     │
     └──► Redis DB 2: инвалидация search:*      │
                                                │
FastAPI /search ──► Redis DB 2 cache ──miss──► app.search.search_products()
FastAPI /health ──► ping Elasticsearch + ping Redis DB 2
```

### Компоненты

- **Parser** (`app/parser.py`) — загружает товары из публичного API [DummyJSON](https://dummyjson.com/products) и преобразует их в `Product`.
- **Модель** (`app/models.py`) — dataclass `Product`, единый формат данных между парсером, Celery, Elasticsearch и API.
- **Celery** (`app/celery_app.py`, `app/tasks.py`) — worker выполняет задачу парсинга/индексации, beat запускает её по расписанию каждые 5 минут.
- **Elasticsearch** (`app/elastic_client.py`, `app/search.py`) — хранение товаров, явный маппинг индекса, bulk-индексация, полнотекстовый поиск и фильтры.
- **Redis** (`app/config.py`, `app/cache.py`, `app/celery_app.py`) — используется как брокер Celery (DB 0), backend результатов Celery (DB 1) и кэш ответов поиска (DB 2).
- **FastAPI** (`app/api.py`) — HTTP API для поиска и проверки состояния зависимостей.

## Стек

- Python 3.12+
- FastAPI + Uvicorn
- Celery + eventlet
- Redis 7
- Elasticsearch 8.13
- Docker / Docker Compose

## Структура проекта

```text
.
├── app/
│   ├── __init__.py          # Пакет приложения
│   ├── api.py               # FastAPI-эндпоинты /search и /health
│   ├── cache.py             # Кэш результатов поиска в Redis
│   ├── celery_app.py        # Конфигурация Celery, брокер/backend, beat schedule
│   ├── config.py            # Переменные окружения и настройки индекса
│   ├── elastic_client.py    # Клиент Elasticsearch, маппинг, bulk-индексация
│   ├── models.py            # Dataclass Product
│   ├── parser.py            # Загрузка и нормализация товаров из DummyJSON
│   ├── search.py            # Поиск товаров в Elasticsearch
│   └── tasks.py             # Celery-задача parse_and_index_products
├── docker-compose.yml       # Redis, Elasticsearch, worker, beat, api
├── Dockerfile
├── pyproject.toml           # Настройки Ruff
├── requirements.txt
└── README.md
```

## Конфигурация

Настройки читаются из переменных окружения (`.env` поддерживается через `python-dotenv`):

| Переменная | По умолчанию | Назначение |
|---|---|---|
| `REDIS_URL` | `redis://localhost:6379/0` | Базовый URL Redis. Используется как брокер Celery (DB 0), для backend результатов Celery берётся DB 1, для кэша поиска — DB 2. |
| `ES_URL` | `http://localhost:9200` | Адрес Elasticsearch. |
| `ES_INDEX` | `products` | Имя индекса Elasticsearch (задаётся в `app/config.py`). |

Пример `.env` для локального запуска вне Docker:

```env
REDIS_URL=redis://localhost:6379/0
ES_URL=http://localhost:9200
```

В `docker-compose.yml` сервисы `worker`, `beat` и `api` получают `REDIS_URL=redis://redis:6379/0` и `ES_URL=http://elasticsearch:9200`.

## Запуск через Docker Compose

Самый простой способ поднять весь сервис:

```bash
docker compose up --build
```

Будут запущены сервисы:

| Сервис | Назначение | Порты |
|---|---|---|
| `redis` | Брокер Celery, backend результатов, кэш поиска | `6379:6379` |
| `elasticsearch` | Хранилище и поиск товаров | `9200:9200` |
| `worker` | Celery worker, выполняет задачу индексации | — |
| `beat` | Celery beat, планирует периодическую индексацию | — |
| `api` | FastAPI-приложение | `8000:8000` |

После запуска:

- API: `http://localhost:8000`
- Swagger UI: `http://localhost:8000/docs`
- Elasticsearch: `http://localhost:9200`

## Локальный запуск

### 1. Установка зависимостей

```bash
python -m venv .venv
.venv\Scripts\activate        # Windows PowerShell: .venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

### 2. Инфраструктура

Можно поднять только Redis и Elasticsearch:

```bash
docker compose up -d redis elasticsearch
```

### 3. Celery worker и beat

Worker:

```bash
celery -A app.celery_app.celery_app worker --loglevel=info --pool=eventlet
```

Beat (в отдельном терминале):

```bash
celery -A app.celery_app.celery_app beat --loglevel=info
```

Beat по расписанию `every 5 minutes` отправляет задачу `app.tasks.parse_and_index_products` с аргументом `limit=50`.

### 4. FastAPI

```bash
uvicorn app.api:api --host 0.0.0.0 --port 8000
```

### 5. Ручной запуск задачи

Задачу можно отправить вручную через Celery:

```python
from app.tasks import parse_and_index_products

parse_and_index_products.delay(limit=100)
```

> Примечание: задача настроена с `ignore_result=True`, поэтому результат не сохраняется как обычный Celery result, доступный через `.get()`. Для проверки фактической индексации используйте логи worker'а, endpoint `/health` и `/search`.

## API

### `GET /search`

Ищет товары в Elasticsearch. Перед обращением к Elasticsearch проверяет Redis-кэш; при промахе сохраняет результат в кэш.

Параметры query string:

| Параметр | Тип | По умолчанию | Описание |
|---|---|---|---|
| `query` | `string \| null` | `null` | Полнотекстовый поиск по `title` и `description`. |
| `brand` | `string \| null` | `null` | Точный фильтр по бренду (`keyword`). |
| `category` | `string \| null` | `null` | Точный фильтр по категории (`keyword`). |
| `min_price` | `float \| null` | `null` | Минимальная цена, `>= 0`. |
| `max_price` | `float \| null` | `null` | Максимальная цена, `>= 0`. |
| `in_stock` | `bool \| null` | `null` | Если `true`, возвращаются только товары со `stock > 0`. |
| `size` | `int` | `10` | Количество результатов, от `1` до `100`. |

Пример запроса:

```bash
curl "http://localhost:8000/search?query=phone&category=smartphones&min_price=100&max_price=1000&in_stock=true&size=5"
```

Пример ответа:

```json
{
  "items": [
    {
      "source_id": 1,
      "title": "Example Product",
      "brand": "Example Brand",
      "category": "smartphones",
      "price": 499.0,
      "description": "Product description",
      "rating": 4.5,
      "stock": 10,
      "updated_at": "2026-11-29T12:00:00+00:00"
    }
  ],
  "source": "elasticsearch"
}
```

Поле `source` имеет значение `"cache"` или `"elasticsearch"`.

### `GET /health`

Проверяет доступность API и зависимостей.

Пример ответа:

```json
{
  "status": "ok",
  "elasticsearch": true,
  "redis_cache": true
}
```

`status` отражает состояние самого API; состояния `elasticsearch` и `redis_cache` возвращаются отдельно.

## Поля товара

| Поле | Тип в Python | Тип в Elasticsearch | Назначение |
|---|---|---|---|
| `source_id` | `int` | `keyword` | ID товара в источнике; используется как `_id` документа Elasticsearch. |
| `title` | `str` | `text` | Название товара, участвует в полнотекстовом поиске. |
| `brand` | `str \| None` | `keyword` | Бренд, точный фильтр. |
| `category` | `str` | `keyword` | Категория, точный фильтр. |
| `price` | `float` | `float` | Цена. |
| `description` | `str` | `text` | Описание, участвует в полнотекстовом поиске. |
| `rating` | `float` | `float` | Рейтинг товара. |
| `stock` | `int` | `integer` | Остаток на складе. |
| `updated_at` | `datetime` | `date` | Время последнего обновления записи (UTC, ISO-строка в API/индексе). |

## Поведение поиска и кэша

- Текстовый запрос (`query`) выполняется в `must` через `multi_match` по полям `title` и `description`, поэтому влияет на `_score`.
- Фильтры (`brand`, `category`, `min_price`, `max_price`, `in_stock`) выполняются в `filter`, не влияют на релевантность и могут кэшироваться Elasticsearch.
- Если `query` не передан, используется `match_all`.
- Ключ кэша поиска строится как `search:<md5(json(search_params, sort_keys=True))>`.
- Кэш поиска хранится в Redis DB 2, TTL — 60 секунд (`CACHE_TTL_SECONDS`).
- После успешной индексации задача `parse_and_index_products` вызывает `invalidate_search_cache()`, удаляя ключи `search:*`.
- `source_id` используется как `_id` документа в Elasticsearch, поэтому повторная индексация обновляет существующий товар, а не создаёт дубликат.

## Тесты

Тесты лежат в каталоге `tests/` и не требуют запущенных Docker-сервисов: внешние границы (DummyJSON, Elasticsearch, Redis) заменены моками и in-memory двойниками.

Запуск:

```bash
python -m pytest
```

Проверка стиля тестов:

```bash
python -m ruff check tests
```

Что покрыто:

- `test_models.py` — сериализация `Product.to_dict()`, ISO-дата, JSON-совместимость.
- `test_parser.py` — маппинг полей DummyJSON, дефолты, таймаут, проброс HTTP/сетевых ошибок.
- `test_cache.py` — ключи кэша, hit/miss, TTL, инвалидация `search:*`.
- `test_search.py` — формирование тела запроса ES (multi_match, фильтры, range, size).
- `test_elastic_client.py` — маппинг индекса, bulk-индексация, обработка ошибок bulk.
- `test_tasks.py` — порядок шагов Celery-задачи, успешный путь, ретраи при ошибках.
- `test_api.py` — `/search` (cache hit/miss, проброс параметров, валидация) и `/health`.

## TODO

- [ ] Добавить мониторинг Celery (Flower/Prometheus) и метрики приложения.
- [ ] Расширить обработку ошибок источника и политику ретраев/алертов.
