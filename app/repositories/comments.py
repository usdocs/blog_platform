'''Доступ к данным комментариев.'''

from typing import cast

from sqlalchemy import select
from sqlalchemy.orm import selectinload
from sqlalchemy.sql.elements import ColumnElement

from app.core.enums import CommentStatus
from app.models.comment import Comment
from app.models.user import User
from app.repositories.base import BaseRepository


class CommentRepository(BaseRepository):
    '''Репозиторий комментариев: CRUD и список по статье.'''

    async def get_with_author(
        self, comment_id: int
    ) -> Comment | None:
        '''Возвращает комментарий вместе с автором или ``None``.'''
        stmt = (
            select(Comment)
            .where(Comment.id == comment_id)
            .options(selectinload(Comment.author))
        )
        result = await self._scalar(stmt)
        return cast(Comment | None, result)

    async def list_comments(
        self,
        page: int,
        size: int,
        *,
        filters: list[ColumnElement[bool]],
    ) -> tuple[list[Comment], int, int]:
        '''Возвращает страницу комментариев, отфильтрованную ``filters``.

        WHERE-выражения строит сервисный слой (он решает, активен ли
        фильтр по статусу); репозиторий применяет их к запросу и
        пагинирует.
        '''
        stmt = (
            select(Comment)
            .options(selectinload(Comment.author))
            .where(*filters)
            .order_by(Comment.created_at.desc())
        )

        return await self.paginate(stmt, page, size)

    async def create(
        self,
        *,
        text: str,
        article_id: int,
        author: User,
        status: CommentStatus,
    ) -> Comment:
        '''Создаёт комментарий и возвращает его (с идентификатором из БД).'''
        comment = Comment(
            text=text,
            article_id=article_id,
            author=author,
            status=status,
        )
        await self.add(comment)
        return comment
