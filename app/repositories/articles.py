'''Доступ к данным статей.'''

from typing import cast

from sqlalchemy import func, select
from sqlalchemy.orm import selectinload
from sqlalchemy.sql.elements import ColumnElement

from app.models.article import Article
from app.models.comment import Comment
from app.models.like import Like
from app.repositories.base import BaseRepository


class ArticleRepository(BaseRepository):
    '''Репозиторий статей: чтение, список, счётчики и обновление.'''

    async def get_with_relations(
        self, article_id: int
    ) -> Article | None:
        '''Возвращает статью вместе с автором и категорией или ``None``.

        Связи ``author`` и ``category`` загружаются через ``selectinload``,
        потому что асинхронный lazy-load в SQLAlchemy недоступен.
        '''
        stmt = (
            select(Article)
            .where(Article.id == article_id)
            .options(
                selectinload(Article.author),
                selectinload(Article.category),
            )
        )
        result = await self._scalar(stmt)
        return cast(Article | None, result)

    async def list_articles(
        self,
        page: int,
        size: int,
        *,
        filters: list[ColumnElement[bool]],
    ) -> tuple[list[Article], int, int]:
        '''Возвращает страницу статей, отфильтрованную условиями ``filters``.

        WHERE-выражения строит сервисный слой (он решает, какие фильтры
        активны); репозиторий лишь применяет их к запросу и пагинирует.
        '''
        stmt = (
            select(Article)
            .options(
                selectinload(Article.author),
                selectinload(Article.category),
            )
            .where(*filters)
            .order_by(Article.created_at.desc())
        )
        return await self.paginate(stmt, page, size)

    async def count_by_author(self, author_id: int) -> int:
        '''Количество статей автора (включая черновики).'''
        stmt = (
            select(func.count())
            .select_from(Article)
            .where(Article.author_id == author_id)
        )

        return int(await self._scalar(stmt) or 0)

    async def count_for(self, article_id: int) -> tuple[int, int] | None:
        '''Считает лайки и комментарии статьи одним запросом.

        Возвращает кортеж ``(лайки, комментарии)`` или ``None``, если
        статьи нет. Подсчёт сделан одним ``SELECT`` из таблицы статей с
        двумя скалярными ``COUNT``-подзапросами: ``FROM articles`` даёт
        ровно одну строку, поэтому пустой результат означает отсутствие
        статьи и позволяет отличить её от нулевой статистики.
        '''
        likes_count = (
            select(func.count())
            .select_from(Like)
            .where(Like.article_id == article_id)
            .correlate(None)
            .scalar_subquery()
        )
        comments_count = (
            select(func.count())
            .select_from(Comment)
            .where(Comment.article_id == article_id)
            .correlate(None)
            .scalar_subquery()
        )
        stmt = (
            select(likes_count, comments_count)
            .select_from(Article)
            .where(Article.id == article_id)
        )
        result = await self._execute(stmt)

        return cast(tuple[int, int] | None, result.first())
