'''Тесты перевода ошибок между слоями.

Проверяют два перехода: ошибка БД → доменное исключение (сервисный слой,
``db_error``) и доменное исключение → ``HTTPException`` (слой
представления, ``to_http_exception``).
'''

from sqlalchemy.exc import IntegrityError, SQLAlchemyError

from app.api.exceptions import to_http_exception
from app.core.exceptions import (
    ConflictError,
    DatabaseError,
    NotFoundError,
)
from app.services.common import db_error


def test_db_error_integrity_to_conflict():
    '''Нарушение целостности переводится в ``ConflictError``.'''
    exc = db_error(IntegrityError('INSERT', None, None))
    assert isinstance(exc, ConflictError)


def test_db_error_sql_to_database_error():
    '''Прочая ошибка БД переводится в ``DatabaseError``.'''
    assert isinstance(db_error(SQLAlchemyError('db down')), DatabaseError)


def test_to_http_exception_maps_status_code():
    '''Доменное исключение превращается в HTTPException с верным кодом.'''
    exc = to_http_exception(NotFoundError('Статья не найдена'))
    assert exc.status_code == 404
    assert exc.detail == 'Статья не найдена'
