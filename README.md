# Market Search

Сервис парсинга, индексации и поиска товаров.

## Архитектура

```
DummyJSON API → Parser → Celery → Elasticsearch → Search API
                  ↓
                Redis (брокер)
```

- **Parser** (`app/parser.py`) — загружает товары из публичного API DummyJSON и приводит их к единому формату `Product`.
- **Celery** (`app/tasks.py`) — асинхронная задача парсинга и индексации с автоматическими повторами при ошибках.
- **Elasticsearch** (`app/elastic_client.py`, `app/search.py`) — хранение и поиск товаров: полнотекстовый запрос по названию/описанию, фильтры по бренду, категории, цене, наличию.
- **Модель** (`app/models.py`) — единый dataclass `Product`, который используют все слои системы.

## Запуск

### 1. Зависимости

- Python 3.12+
- Docker и Docker Compose

### 2. Среда

```bash
pip install -r requirements.txt
```

Создайте `.env` рядом с `docker-compose.yml`:

```env
REDIS_URL=redis://localhost:6379/0
ES_URL=http://localhost:9200
```

### 3. Инфраструктура

```bash
docker compose up -d
```

Запускает Redis (6379) и Elasticsearch (9200) в single-node режиме.

### 4. Задача парсинга

```bash
celery -A app.celery_app worker --loglevel=info -P eventlet
```

В отдельном терминале отправьте задачу:

```bash
python check_step3.py
```

Или напрямую:

```python
from app.tasks import parse_and_index_products

result = parse_and_index_products.delay(limit=100)
print(result.get(timeout=60))
```

### 5. Быстрая проверка (без Celery)

```bash
python check_step.py
```

Загружает 50 товаров, индексирует и выполняет тестовый поиск.

## Структура

```
.
├── app/
│   ├── __init__.py
│   ├── api.py            # FastAPI-роуты (TODO)
│   ├── celery_app.py     # Конфигурация Celery
│   ├── config.py         # Переменные окружения
│   ├── elastic_client.py # Создание индекса, маппинг, bulk-индексация
│   ├── models.py         # Dataclass Product
│   ├── parser.py         # Загрузка товаров из DummyJSON
│   ├── search.py         # Поиск с фильтрами
│   └── tasks.py          # Celery-задачи
├── docker-compose.yml
├── requirements.txt
├── check_step.py         # Быстрая проверка шага 2
└── check_step3.py        # Проверка шага 3 (Celery)
```

## Поля товара

| Поле         | Тип      | Назначение                           |
|------------- |----------|--------------------------------------|
| source_id    | keyword  | Уникальный ID, используется как `_id`|
| title        | text     | Название, полнотекстовый поиск       |
| brand        | keyword  | Бренд, фильтр / агрегация            |
| category     | keyword  | Категория, фильтр / агрегация        |
| price        | float    | Цена                                 |
| description  | text     | Описание, полнотекстовый поиск       |
| rating       | float    | Рейтинг                              |
| stock        | integer  | Остаток на складе                    |
| updated_at   | date     | Время последнего обновления (UTC)    |

## Поиск

Функция `search_products()` поддерживает:

- **query_text** — полнотекстовый поиск по `title` + `description`
- **brand** — точный фильтр по бренду
- **category** — точный фильтр по категории
- **min_price / max_price** — диапазон цен
- **in_stock** — только товары со складом > 0
- **size** — количество результатов

Текстовый запрос выполняется в `must` (влияет на `_score`), фильтры — в `filter` (кэшируются, не влияют на релевантность).

## TODO

- [ ] Реализовать FastAPI-сервер (`app/api.py`)
- [ ] Добавить CORS, валидацию запросов, пагинацию
- [ ] Scheduled-задачи для регулярного обновления индекса
- [ ] Мониторинг задач (Flower)
