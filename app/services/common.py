'''Общие элементы сервисного слоя.

Конкретные сервисы наследуют от ``Service``, чтобы получить общие
операции ``get_or_404`` и ``exists``. Здесь же определены ``db_error``,
``is_privileged_user`` и ``is_admin``.

``db_error`` нужен для перевода ошибок: репозитории логируют
техническую ошибку базы данных и пробрасывают её выше, а сервисный слой
ловит ``SQLAlchemyError`` и через ``raise db_error(exc) from exc``
переводит её в доменное исключение ``ConflictError`` либо
``DatabaseError`` (без логирования).
'''

from typing import TypeVar

from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.enums import UserRole
from app.core.exceptions import (
    ConflictError,
    DatabaseError,
    DomainError,
    NotFoundError,
)
from app.db.base import HasIntId
from app.models.user import User
from app.repositories.base import BaseRepository

# Тип модели с идентификатором: ``get_or_404`` выводит из него класс
# возвращаемого объекта, а ``exists`` передаёт модель в ``EXISTS``-запрос.
_ModelT = TypeVar('_ModelT', bound=HasIntId)


def db_error(exc: SQLAlchemyError) -> DomainError:
    '''Возвращает доменное исключение для ошибки базы данных.

    Нарушение целостности переводится в ``ConflictError``, прочие ошибки
    доступа к базе данных — в ``DatabaseError``. Вызывается из ``except``
    блока публичных методов сервисов: ``raise db_error(exc) from exc``.
    Техническую ошибку уже залогировал репозиторий, поэтому сервис её
    повторно не логирует.
    '''
    if isinstance(exc, IntegrityError):
        return ConflictError('Конфликт с существующими данными')

    return DatabaseError('База данных недоступна')


def is_privileged_user(user: User | None) -> bool:
    '''Модератор и администратор имеют расширенные права просмотра.'''
    return user is not None and user.role in (
        UserRole.moderator,
        UserRole.admin,
    )


def is_admin(user: User | None) -> bool:
    '''Только администратор управляет чужими статьями.'''
    return user is not None and user.role == UserRole.admin


class Service:
    '''Базовый сервис: доступ к базовому репозиторию и поиск объектов.'''

    def __init__(self, db: AsyncSession) -> None:
        '''Создаёт базовый репозиторий для обобщённого поиска по id.'''
        self._repository = BaseRepository(db)

    async def exists(
        self,
        model: type[_ModelT],
        obj_id: int,
    ) -> bool:
        '''Есть ли объект с таким идентификатором.

        ``EXISTS`` останавливается на первой совпавшей строке и не читает
        колонки таблицы — вызывающему нужен только ответ «есть или нет».
        '''
        return await self._repository.exists_by_id(model, obj_id)

    async def get_or_404(
        self,
        model: type[_ModelT],
        obj_id: int,
        detail: str = 'Объект не найден',
    ) -> _ModelT:
        '''Возвращает объект по идентификатору или поднимает ``NotFoundError``.

        Репозиторий возвращает ``None``, если объекта нет; бизнес-логика
        преобразует этот результат в доменное исключение с понятным текстом,
        которое слой представления отображает как 404.
        '''
        obj = await self._repository.get_by_id(model, obj_id)
        if obj is None:
            raise NotFoundError(detail)

        return obj
