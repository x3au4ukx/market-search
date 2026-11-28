"""Проверка шага 2: индексация товаров и поиск."""

import logging

from app.elastic_client import get_elastic_client, create_index_if_not_exists, index_products
from app.parser import fetch_products
from app.search import search_products

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")

client = get_elastic_client()
create_index_if_not_exists(client)

# Загружаем и индексируем
products = fetch_products(limit=50)
index_products(client, products)

# Небольшая пауза, чтобы ES успел обновить индекс (refresh_interval по умолчанию 1s)
import time
time.sleep(1)

print("\n--- Поиск: Все товары ---")
results = search_products(client, size=50, max_price=2)
for item in results:
    print(f"  {item['title']} | {item['brand']} | ${item['price']}")
