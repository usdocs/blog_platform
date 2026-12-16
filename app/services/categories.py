'''Бизнес-логика категорий: CRUD и поиск.

``CategoryService`` — класс-хендлер, получающий репозиторий категорий
через конструктор.
'''

from sqlalchemy import func
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.sql.elements import ColumnElement

from app.core.exceptions import ConflictError
from app.models.category import Category
from app.repositories.categories import CategoryRepository
from app.schemas.category import (
    CategoryCreate,
    CategoryRead,
    CategoryReadList,
    CategoryUpdate,
)
from app.schemas.common import Page
from app.services.common import Service, db_error


class CategoryService(Service):
    '''Хендлер категорий: CRUD и поиск.'''

    def __init__(
        self,
        db: AsyncSession,
        categories: CategoryRepository,
    ) -> None:
        '''Сохраняет репозиторий категорий.'''
        super().__init__(db)
        self._categories = categories

    async def list_categories(
        self,
        page: int,
        size: int,
        search: str | None = None,
    ) -> Page[CategoryRead]:
        '''Список категорий с пагинацией и поиском.

        WHERE-выражения строит сервисный слой: без поиска список пустой и
        репозиторий отдаёт все категории.
        '''
        filters: list[ColumnElement[bool]] = []

        if search:
            # Поиск нечувствителен к регистру: ``lower()`` корректно
            # работает и с кириллицей. Значение подставляется как
            # параметр, что защищает от SQL-инъекций.
            filters.append(
                func.lower(Category.name).contains(search.lower())
            )

        try:
            items, total, pages = await self._categories.list_categories(
                page, size, filters=filters
            )

        except SQLAlchemyError as exc:
            raise db_error(exc) from exc

        result = CategoryReadList.model_validate({'items': items})

        return Page(
            items=result.items, total=total, page=page, size=size, pages=pages
        )

    async def create_category(
        self,
        data: CategoryCreate
    ) -> CategoryRead:
        '''Создаёт категорию.

        Уникальность названия держит индекс ``ix_categories_name``, и
        гонка двух параллельных запросов завершается там же:
        ``IntegrityError`` переводится в общий ``ConflictError``.
        '''
        # Отдельная проверка даёт внятный 409 про занятое название.
        try:
            name_exists = await self._categories.name_exists(data.name)

        except SQLAlchemyError as exc:
            raise db_error(exc) from exc

        if name_exists:
            raise ConflictError(
                'Категория с таким названием уже существует'
            )

        try:
            category = await self._categories.create(data.name)

        except SQLAlchemyError as exc:
            raise db_error(exc) from exc

        return CategoryRead.model_validate(category)

    async def read_category(self, category_id: int) -> CategoryRead:
        '''Возвращает категорию по идентификатору.'''
        try:
            category = await self.get_or_404(
                Category, category_id, 'Категория не найдена'
            )

        except SQLAlchemyError as exc:
            raise db_error(exc) from exc

        return CategoryRead.model_validate(category)

    async def update_category(
        self,
        category_id: int,
        data: CategoryUpdate,
    ) -> CategoryRead:
        '''Обновляет название категории.'''
        try:
            category = await self.get_or_404(
                Category, category_id, 'Категория не найдена'
            )

        except SQLAlchemyError as exc:
            raise db_error(exc) from exc

        try:
            category = await self._categories.update(category, name=data.name)

        except SQLAlchemyError as exc:
            raise db_error(exc) from exc

        return CategoryRead.model_validate(category)

    async def delete_category(self, category_id: int) -> None:
        '''Удаляет категорию.

        Категорию со статьями не отдаёт удалить база данных:
        ``ondelete='RESTRICT'`` на внешнем ключе статей вызывает
        ``IntegrityError`` от ``DELETE``, и он переводится в
        ``ConflictError`` -> 409.
        '''
        try:
            category = await self.get_or_404(
                Category, category_id, 'Категория не найдена'
            )

        except SQLAlchemyError as exc:
            raise db_error(exc) from exc

        try:
            await self._categories.delete(category)

        except SQLAlchemyError as exc:
            raise db_error(exc) from exc
