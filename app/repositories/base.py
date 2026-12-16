'''Базовый репозиторий: выборка по id, пагинация и логирование ошибок БД.

Все конкретные репозитории наследуют от ``BaseRepository`` и получают
готовые операции ``get_by_id`` и ``paginate``, а также методы записи
``add``, ``update`` и ``delete`` и защищённые помощники ``_scalar``,
``_scalars`` и ``_execute``. Они оборачивают вызовы
SQLAlchemy и логируют технические ошибки базы данных на уровне доступа
к данным, после чего пробрасывают
исключение выше: перевод в доменные исключения выполняет сервисный слой.
'''

import logging
from math import ceil
from typing import Any, TypeVar, cast

from sqlalchemy import Select, func, select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.base import HasIntId

logger = logging.getLogger(__name__)

# Тип модели с идентификатором: из него ``get_by_id`` выводит класс
# возвращаемого объекта, а ``exists_by_id`` берёт колонку ``id`` для
# ``EXISTS``-запроса.
_ModelT = TypeVar('_ModelT', bound=HasIntId)


class BaseRepository:
    '''Базовый репозиторий: сессия и общие операции доступа к данным.'''

    def __init__(self, db: AsyncSession) -> None:
        '''Сохраняет сессию БД для выполнения запросов.'''
        self._db = db

    async def get_by_id(
        self,
        model: type[_ModelT],
        obj_id: int,
    ) -> _ModelT | None:
        '''Возвращает объект по идентификатору или ``None``.

        Метод обобщённый: конкретный тип возвращаемого объекта выводится
        из переданной модели, поэтому вызывающий код получает не ``Any``.
        Ошибку базы данных метод логирует и пробрасывает выше.
        '''
        try:
            obj = await self._db.get(model, obj_id)

        except SQLAlchemyError:
            logger.exception('Ошибка базы данных')
            raise

        return cast(_ModelT | None, obj)

    async def exists_by_id(
        self,
        model: type[_ModelT],
        obj_id: int,
    ) -> bool:
        '''Есть ли объект модели с таким идентификатором.

        ``EXISTS`` останавливается на первой совпавшей строке и не читает
        колонки таблицы. Колонка ``id`` есть у всех моделей проекта: она
        объявлена первичным ключом.
        '''
        stmt = select(
            select(model.id)
            .where(model.id == obj_id)
            .exists()
        )

        return bool(await self._scalar(stmt))

    async def paginate(
        self,
        stmt: Select,
        page: int,
        size: int,
    ) -> tuple[list[Any], int, int]:
        '''Применяет пагинацию к запросу.

        Возвращает кортеж ``(items, total, pages)``.
        '''
        count_stmt = select(func.count()).select_from(stmt.subquery())
        total = await self._scalar(count_stmt) or 0
        items_stmt = stmt.offset((page - 1) * size).limit(size)
        items = list((await self._scalars(items_stmt)).all())
        pages = ceil(total / size) if total else 1
        return items, total, pages

    async def _scalar(self, stmt: Select) -> Any:
        '''Выполняет запрос одной строки, логируя ошибки базы данных.'''
        try:
            return await self._db.scalar(stmt)

        except SQLAlchemyError:
            logger.exception('Ошибка базы данных')
            raise

    async def _scalars(self, stmt: Select) -> Any:
        '''Выполняет запрос набора строк, логируя ошибки базы данных.'''
        try:
            return await self._db.scalars(stmt)

        except SQLAlchemyError:
            logger.exception('Ошибка базы данных')
            raise

    async def _execute(self, stmt: Select) -> Any:
        '''Выполняет произвольный запрос, логируя ошибки базы данных.'''
        try:
            return await self._db.execute(stmt)

        except SQLAlchemyError:
            logger.exception('Ошибка базы данных')
            raise

    async def add(self, obj: Any) -> Any:
        '''Добавляет объект, фиксирует вставку и перечитывает его.

        Фиксация выполняется сразу: ошибка целостности (например,
        нарушение уникальности) возникает именно при коммите, а не в
        момент ``add``. Сам ``add`` синхронный даже в асинхронной
        сессии: он не обращается к БД, а только регистрирует объект.
        ``refresh`` возвращает в объект значения, которые поставила
        база, — идентификатор и колонки по умолчанию.
        '''
        try:
            self._db.add(obj)
            await self._db.commit()
            await self._db.refresh(obj)

        except SQLAlchemyError:
            await self._db.rollback()
            logger.exception('Ошибка базы данных')
            raise

        return obj

    async def update(self, obj: Any, **fields: Any) -> Any:
        '''Присваивает поля, фиксирует обновление и перечитывает объект.

        В ``fields`` передают только те значения, которые нужно изменить:
        SQLAlchemy сравнивает состояние объекта с базой и сама формирует
        ``UPDATE`` при коммите. ``refresh`` возвращает в объект значения,
        которые поставила база.
        '''
        for name, value in fields.items():
            setattr(obj, name, value)

        try:
            await self._db.commit()
            await self._db.refresh(obj)

        except SQLAlchemyError:
            await self._db.rollback()
            logger.exception('Ошибка базы данных')
            raise

        return obj

    async def delete(self, obj: Any) -> None:
        '''Удаляет объект и фиксирует удаление, логируя ошибки БД.'''
        try:
            await self._db.delete(obj)
            await self._db.commit()

        except SQLAlchemyError:
            await self._db.rollback()
            logger.exception('Ошибка базы данных')
            raise
