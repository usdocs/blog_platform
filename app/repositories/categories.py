'''Доступ к данным категорий.'''

from sqlalchemy import select
from sqlalchemy.sql.elements import ColumnElement

from app.models.category import Category
from app.repositories.base import BaseRepository


class CategoryRepository(BaseRepository):
    '''Репозиторий категорий: чтение, список и создание.'''

    async def name_exists(self, name: str) -> bool:
        '''Есть ли категория с таким названием.

        ``EXISTS`` останавливается на первой совпавшей строке и не читает
        колонки таблицы — вызывающему нужен только ответ «есть или нет».
        '''
        stmt = select(
            select(Category.id)
            .where(Category.name == name)
            .exists()
        )
        return bool(await self._scalar(stmt))

    async def list_categories(
        self,
        page: int,
        size: int,
        *,
        filters: list[ColumnElement[bool]],
    ) -> tuple[list[Category], int, int]:
        '''Возвращает страницу категорий, отфильтрованную ``filters``.

        WHERE-выражения строит сервисный слой (он решает, активен ли
        поиск); репозиторий применяет их к запросу, сортирует по
        названию и пагинирует.
        '''
        stmt = (
            select(Category)
            .where(*filters)
            .order_by(Category.name)
        )
        return await self.paginate(stmt, page, size)

    async def create(self, name: str) -> Category:
        '''Создаёт категорию и возвращает её (с идентификатором из БД).'''
        category = Category(name=name)
        await self.add(category)
        return category
