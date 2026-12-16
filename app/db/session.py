'''Настройка асинхронного движка и сессий SQLAlchemy.'''

from collections.abc import AsyncGenerator

from sqlalchemy.ext.asyncio import (
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)

from app.core.config import settings

# Асинхронный движок для PostgreSQL (драйвер asyncpg)
engine = create_async_engine(
    settings.database_url,
    echo=settings.debug,
    future=True,
)

# Фабрика асинхронных сессий
async_session_factory = async_sessionmaker(
    engine,
    class_=AsyncSession,
    expire_on_commit=False,
    autoflush=False,
)


async def get_db() -> AsyncGenerator[AsyncSession, None]:
    '''Dependency, предоставляющая сессию БД на время обработки запроса.

    При возникновении исключения транзакция откатывается.
    '''
    async with async_session_factory() as session:
        try:
            yield session

        except Exception:
            await session.rollback()
            raise
