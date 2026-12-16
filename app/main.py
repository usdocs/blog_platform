'''Точка входа приложения FastAPI.

Здесь создаётся экземпляр ``FastAPI``, подключаются роутеры и настраивается
жизненный цикл: при старте автоматически применяются миграции Alembic,
благодаря чему база данных создаётся при первом запуске без ручных действий.
'''

from contextlib import asynccontextmanager

from fastapi import FastAPI

from app.api.exceptions import register_exception_handlers
from app.api.router import api_router
from app.core.config import settings
from app.core.logging import configure_logging
from app.db.init_db import run_migrations

# Логирование настраивается до создания приложения.
configure_logging()


@asynccontextmanager
async def lifespan(app: FastAPI):
    '''Управляет жизненным циклом приложения.

    Миграции выполняются именно здесь (а не в Dockerfile), чтобы база
    данных автоматически разворачивалась при первом запуске сервиса
    независимо от способа запуска: ``uvicorn`` напрямую или в контейнере.
    '''
    await run_migrations()
    yield


app = FastAPI(
    title=settings.project_name,
    version='1.0.0',
    lifespan=lifespan,
)

# Доменные исключения бизнес-логики превращаются в HTTP-ответы здесь.
register_exception_handlers(app)

# Все эндпоинты доступны под префиксом /api/v1
app.include_router(api_router, prefix=settings.api_v1_prefix)


@app.get('/health', tags=['health'])
async def health_check() -> dict[str, str]:
    '''Эндпоинт проверки работоспособности сервиса.

    Используется healthcheck'ами и для быстрой проверки, что сервис запущен.
    '''
    return {'status': 'ok'}
