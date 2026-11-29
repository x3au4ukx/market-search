"""Конфигурация приложения.

Централизует настройки, читаемые из переменных окружения (с поддержкой
файла .env через python-dotenv): адрес Redis, адрес Elasticsearch и имя
индекса товаров.

Redis использует одну инстанс с разделением по базам:
DB 0 — брокер Celery, DB 1 — backend результатов Celery, DB 2 — кэш поиска.
Производные URL (DB 1, DB 2) формируются из REDIS_URL в app/celery_app.py
и app/cache.py.
"""

import os

from dotenv import load_dotenv

load_dotenv()

REDIS_URL = os.getenv("REDIS_URL", "redis://localhost:6379/0")
ES_URL = os.getenv("ES_URL", "http://localhost:9200")
ES_INDEX = "products"
