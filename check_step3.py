"""Проверка шага 3: отправка задачи в Celery и ожидание результата."""

import logging
import time

from app.tasks import parse_and_index_products

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")

# Отправляем задачу в очередь. delay() — это ярлык для apply_async().
task = parse_and_index_products.delay(limit=30)
print(f"Задача отправлена. ID: {task.id}")
print("Ждём результата...")

# task.get() блокирует выполнение, пока задача не завершится.
# timeout=60 — не ждать дольше минуты.
result = task.get(timeout=60)
print(f"Результат: {result}")