'''Автоматическое применение миграций Alembic при старте приложения.

Благодаря этому база данных разворачивается автоматически при первом
запуске сервиса (в том числе в Docker Compose) без ручных действий.
'''

import asyncio
import time
from pathlib import Path

from alembic import command  # type: ignore[attr-defined]
from alembic.config import Config

from app.core.config import settings

# Корень проекта (каталог, в котором лежит alembic.ini)
PROJECT_ROOT = Path(__file__).resolve().parents[2]


def _run_migrations_sync(max_retries: int = 10,
                         retry_interval: float = 2.0) -> None:
    '''Синхронно применяет миграции до последней ревизии.

    Повторяет попытку несколько раз: при старте через Docker Compose
    СУБД PostgreSQL может быть ещё не готова к подключению. По умолчанию
    это 10 попыток с интервалом 2 секунды (около 20 секунд ожидания).
    '''
    alembic_cfg = Config(str(PROJECT_ROOT / 'alembic.ini'))
    alembic_cfg.set_main_option(
        'script_location', str(PROJECT_ROOT / 'alembic')
    )
    alembic_cfg.set_main_option('sqlalchemy.url', settings.database_url)

    for attempt in range(1, max_retries + 1):
        try:
            command.upgrade(alembic_cfg, 'head')
            return

        except Exception as exc:  # noqa: BLE001 — повтор подключения
            if attempt == max_retries:
                raise exc

            time.sleep(retry_interval)


async def run_migrations() -> None:
    '''Применяет миграции Alembic, не блокируя event loop.'''
    await asyncio.to_thread(_run_migrations_sync)
