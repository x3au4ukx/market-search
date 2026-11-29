"""Конфигурация Celery: подключение к брокеру, настройки задач и расписание.

Брокер — Redis DB 0 (REDIS_URL), backend результатов — Redis DB 1.
Задачи сериализуются в JSON, worker берёт по одной задаче за раз
(worker_prefetch_multiplier=1) и подтверждает задачи после выполнения
(task_acks_late=True). Beat каждые 5 минут отправляет задачу
app.tasks.parse_and_index_products с limit=50.
"""

import logging
from datetime import timedelta

from celery import Celery

from app.config import REDIS_URL

logger = logging.getLogger(__name__)

CELERY_BROKER_URL = REDIS_URL
CELERY_RESULT_BACKEND = REDIS_URL.replace("/0", "/1")

celery_app = Celery(
    "market_search",
    broker=CELERY_BROKER_URL,
    backend=CELERY_RESULT_BACKEND,
    include=["app.tasks"],
)

celery_app.conf.update(
    task_serializer="json",
    result_serializer="json",
    accept_content=["json"],
    timezone="UTC",
    enable_utc=True,
    result_expires=3600,
    task_acks_late=True,
    worker_prefetch_multiplier=1,
    broker_connection_retry_on_startup=True,
    beat_schedule={
        "parse-and-index-every-5-minutes": {
            "task": "app.tasks.parse_and_index_products",
            "schedule": timedelta(minutes=5),
            "args": (50,),
        },
    },
)
