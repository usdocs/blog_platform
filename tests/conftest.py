'''Общие фикстуры pytest для тестов API.

Порядок действий в этом файле важен:

1. Переменные окружения задаются **до** импорта ``app.*``, чтобы настройки
   приложения (``settings``) и асинхронный движок были созданы с тестовой
   базой данных ``blog_test``.

2. Тестовая база создаётся один раз на сессию, затем применяются миграции
   Alembic. Миграции вызываются вручную, потому что ``ASGITransport``
   (используемый в тестах вместо реального сервера) не запускает lifespan.

3. Перед каждым тестом таблицы очищаются (``TRUNCATE ... CASCADE``), чтобы
   тесты были независимы друг от друга.
'''

import os

# --- Настройка окружения ДО импорта приложения ---
os.environ.setdefault('POSTGRES_DB', 'blog_test')
os.environ.setdefault('POSTGRES_USER', 'blog')
os.environ.setdefault('POSTGRES_PASSWORD', 'blog')
os.environ.setdefault('POSTGRES_HOST', 'localhost')
os.environ.setdefault('POSTGRES_PORT', '5432')
# Стабильный тестовый секрет и отключение внешней ИИ-модели
os.environ.setdefault(
    'JWT_SECRET_KEY',
    'test-secret-key-change-me-please-1234567890',
)
# Пустой ключ гарантирует, что в тестах не выполняются реальные вызовы внешней
# LLM (иначе ключ из файла ``.env`` попал бы в настройки и тесты ходили бы в
# сеть). Переменная окружения имеет приоритет над значениями из ``.env``.
os.environ.setdefault('LLM_API_KEY', '')

import asyncpg  # noqa: E402
import pytest  # noqa: E402
import pytest_asyncio  # noqa: E402
from httpx import ASGITransport, AsyncClient  # noqa: E402
from sqlalchemy import text  # noqa: E402

from app.core.config import settings  # noqa: E402
from app.core.enums import Sentiment  # noqa: E402
from app.db.init_db import run_migrations  # noqa: E402
from app.db.session import async_session_factory, engine  # noqa: E402
from app.main import app  # noqa: E402
from app.services.moderation import (  # noqa: E402
    ModerationResult,
    get_moderation_service,
)

# Таблицы в порядке, безопасном для TRUNCATE с учётом внешних ключей
_TABLES = 'likes, comments, articles, categories, users'


class FakeModerationService:
    '''Заглушка сервиса модерации для тестов (без обращения к LLM).

    Возвращает заданный в ``result`` результат и запоминает переданный
    текст в ``calls``, чтобы тесты могли проверить, что анализ вызывался.
    '''

    def __init__(self) -> None:
        self.result = ModerationResult(
            sentiment=Sentiment.positive, age_rating=0,
        )
        self.calls: list[str] = []

    async def analyze(self, text: str) -> ModerationResult:
        '''Возвращает заранее заданный результат модерации.'''
        self.calls.append(text)
        return self.result


# Единственный экземпляр заглушки; сбрасывается перед каждым тестом.
_fake_moderation = FakeModerationService()


async def _create_test_database() -> None:
    '''Создаёт тестовую базу данных, если её ещё нет.

    Подключение выполняется к служебной базе ``postgres``, потому что команду
    ``CREATE DATABASE`` нельзя выполнить, уже подключившись к создаваемой БД.
    '''
    conn = await asyncpg.connect(
        host=settings.postgres_host,
        port=settings.postgres_port,
        user=settings.postgres_user,
        password=settings.postgres_password,
        database='postgres',
    )
    try:
        exists = await conn.fetchval(
            'SELECT 1 FROM pg_database WHERE datname = $1',
            settings.postgres_db,
        )
        if not exists:
            # Идентификатор БД нельзя параметризовать, поэтому кавычки вручную
            await conn.execute(f'CREATE DATABASE "{settings.postgres_db}"')

    finally:

        await conn.close()


@pytest_asyncio.fixture(scope='session', autouse=True)
async def _prepare_database():
    '''Подготавливает тестовую БД один раз на всю сессию.'''
    await _create_test_database()
    await run_migrations()
    yield
    # Закрываем пул соединений, чтобы pytest завершился без «висящих» задач
    await engine.dispose()


@pytest_asyncio.fixture(autouse=True)
async def _clean_tables():
    '''Очищает все таблицы перед каждым тестом.

    ``RESTART IDENTITY`` сбрасывает счётчики автоинкремента, чтобы
    идентификаторы в тестах были предсказуемыми.
    '''
    async with async_session_factory() as session:
        await session.execute(
            text(f'TRUNCATE TABLE {_TABLES} RESTART IDENTITY CASCADE')
        )
        await session.commit()

    yield


@pytest.fixture(autouse=True)
def _override_moderation():
    '''Подменяет сервис модерации заглушкой на время каждого теста.

    Это гарантирует, что эндпоинты статей не обращаются к внешней LLM и
    возвращают предсказуемый результат. Перед каждым тестом заглушка
    сбрасывается к значениям по умолчанию.
    '''
    app.dependency_overrides[get_moderation_service] = (
        lambda: _fake_moderation
    )
    _fake_moderation.result = ModerationResult(
        sentiment=Sentiment.positive, age_rating=0,
    )
    _fake_moderation.calls.clear()
    yield
    app.dependency_overrides.pop(get_moderation_service, None)


@pytest.fixture
def fake_moderation():
    '''Возвращает заглушку модерации для настройки в отдельных тестах.'''
    return _fake_moderation


@pytest_asyncio.fixture
async def client():
    '''Асинхронный HTTP-клиент, обращающийся к приложению напрямую.

    ``ASGITransport`` запускает приложение в памяти, без реального сервера, —
    это быстро и не требует свободного порта.
    '''
    transport = ASGITransport(app=app)
    async with AsyncClient(
        transport=transport, base_url='http://testserver'
    ) as ac:
        yield ac
