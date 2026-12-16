'''Тесты точки входа приложения и его жизненного цикла.'''

import json
import logging

from starlette.requests import Request

from app.api.exceptions import handle_unexpected_exception
from app.core.logging import configure_logging
from app.main import app, lifespan


async def test_health_check(client):
    '''Эндпоинт /health сообщает, что сервис работает.'''
    response = await client.get('/health')
    assert response.status_code == 200
    assert response.json() == {'status': 'ok'}


async def test_lifespan_applies_migrations():
    '''Lifespan при старте применяет миграции без ошибок.'''
    # Миграции уже применены фикстурой подготовки БД, поэтому повторный
    # запуск идемпотентен и должен просто завершиться без исключения.
    async with lifespan(app):
        pass


async def test_unexpected_exception_returns_500():
    '''Непредвиденное исключение превращается в 500 без внутренних деталей.'''
    scope = {
        'type': 'http',
        'method': 'GET',
        'path': '/api/v1/articles',
        'raw_path': b'/api/v1/articles',
        'query_string': b'',
        'headers': [],
        'scheme': 'http',
        'server': ('testserver', 80),
        'client': ('testclient', 50000),
        'root_path': '',
    }
    response = await handle_unexpected_exception(
        Request(scope), RuntimeError('boom')
    )
    assert response.status_code == 500
    assert json.loads(response.body)['detail'] == 'Внутренняя ошибка сервера'


def test_configure_logging_idempotent():
    '''Повторная настройка логирования не добавляет дублирующий обработчик.'''
    root = logging.getLogger()
    configure_logging()  # гарантируем, что хотя бы один обработчик есть
    before = len(root.handlers)
    configure_logging()
    assert len(root.handlers) == before
