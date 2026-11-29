"""Пакет приложения Market Search.

Содержит слои системы: загрузку данных (parser), модель (models),
индексацию и поиск в Elasticsearch (elastic_client, search),
асинхронные задачи (celery_app, tasks), кэш (cache), HTTP API (api)
и конфигурацию (config).
"""
