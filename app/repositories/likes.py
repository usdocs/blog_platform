'''Доступ к данным лайков.'''

from typing import cast

from sqlalchemy import select

from app.models.like import Like
from app.models.user import User
from app.repositories.base import BaseRepository


class LikeRepository(BaseRepository):
    '''Репозиторий лайков: поставить, снять, список.'''

    async def get(self, article_id: int, user_id: int) -> Like | None:
        '''Возвращает лайк пользователя статье или ``None``.'''
        stmt = select(Like).where(
            Like.article_id == article_id,
            Like.user_id == user_id,
        )
        result = await self._scalar(stmt)
        return cast(Like | None, result)

    async def list_likes(
        self,
        article_id: int,
        page: int,
        size: int,
    ) -> tuple[list[Like], int, int]:
        '''Возвращает страницу лайков статьи.'''
        stmt = (
            select(Like)
            .where(Like.article_id == article_id)
            .order_by(Like.created_at.desc())
        )
        return await self.paginate(stmt, page, size)

    async def create(self, article_id: int, user: User) -> Like:
        '''Создаёт лайк статьи и возвращает его (с идентификатором из БД).'''
        like = Like(article_id=article_id, user=user)
        await self.add(like)
        return like
