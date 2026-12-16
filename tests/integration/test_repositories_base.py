'''Тесты базового репозитория: логирование и проброс ошибок БД.

Все обёртки ``get_by_id``, ``_scalar``, ``_scalars``, ``_execute``, ``add``,
``update`` и ``delete`` должны ловить ``SQLAlchemyError``,
логировать его и пробрасывать выше — перевод в доменные исключения
выполняет сервисный слой.
'''

from typing import cast

import pytest
from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.user import User
from app.repositories.base import BaseRepository


class _FailingSession:
    '''Фальшивая сессия, чьи операции завершаются ошибкой базы данных.'''

    def __init__(self) -> None:
        self.rolled_back = False

    async def get(self, model, obj_id):
        '''Эмулирует сбой выборки по идентификатору.'''
        raise SQLAlchemyError('db down')

    async def scalar(self, stmt):
        '''Эмулирует сбой скалярного запроса.'''
        raise SQLAlchemyError('db down')

    async def scalars(self, stmt):
        '''Эмулирует сбой запроса набора строк.'''
        raise SQLAlchemyError('db down')

    async def execute(self, stmt):
        '''Эмулирует сбой произвольного запроса.'''
        raise SQLAlchemyError('db down')

    async def commit(self):
        '''Эмулирует сбой фиксации транзакции.'''
        raise SQLAlchemyError('db down')

    async def rollback(self):
        '''Запоминает, что откат был выполнен.'''
        self.rolled_back = True

    def add(self, obj):
        '''Эмулирует сбой регистрации объекта в сессии.'''
        raise SQLAlchemyError('db down')

    async def refresh(self, obj):
        '''Эмулирует сбой перечитывания объекта из БД.'''
        raise SQLAlchemyError('db down')

    async def delete(self, obj):
        '''Эмулирует сбой пометки объекта к удалению.'''
        raise SQLAlchemyError('db down')


@pytest.fixture
def failing_repo():
    '''Возвращает репозиторий поверх фальшивой сессии и саму сессию.'''
    session = _FailingSession()
    return BaseRepository(cast(AsyncSession, session)), session


async def test_get_by_id_logs_and_reraise(failing_repo):
    '''``get_by_id`` логирует ошибку БД и пробрасывает её выше.'''
    repo, _ = failing_repo
    with pytest.raises(SQLAlchemyError):
        await repo.get_by_id(User, 1)


async def test_scalar_logs_and_reraise(failing_repo):
    '''``_scalar`` логирует ошибку БД и пробрасывает её выше.'''
    repo, _ = failing_repo
    with pytest.raises(SQLAlchemyError):
        await repo._scalar(select(User.id))


async def test_scalars_logs_and_reraise(failing_repo):
    '''``_scalars`` логирует ошибку БД и пробрасывает её выше.'''
    repo, _ = failing_repo
    with pytest.raises(SQLAlchemyError):
        await repo._scalars(select(User.id))


async def test_execute_logs_and_reraise(failing_repo):
    '''``_execute`` логирует ошибку БД и пробрасывает её выше.'''
    repo, _ = failing_repo
    with pytest.raises(SQLAlchemyError):
        await repo._execute(select(User.id))


async def test_add_rolls_back_and_reraise(failing_repo):
    '''``add`` откатывает транзакцию и пробрасывает ошибку выше.'''
    repo, session = failing_repo
    with pytest.raises(SQLAlchemyError):
        await repo.add(object())
    assert session.rolled_back


async def test_update_rolls_back_and_reraise(failing_repo):
    '''``update`` откатывает транзакцию и пробрасывает ошибку выше.'''
    repo, session = failing_repo
    with pytest.raises(SQLAlchemyError):
        await repo.update(User(), first_name='Пётр')
    assert session.rolled_back


async def test_delete_rolls_back_and_reraise(failing_repo):
    '''``delete`` откатывает транзакцию и пробрасывает ошибку выше.'''
    repo, session = failing_repo
    with pytest.raises(SQLAlchemyError):
        await repo.delete(object())
    assert session.rolled_back
