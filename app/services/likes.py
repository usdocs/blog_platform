'''Бизнес-логика лайков: поставить, снять, список.

``LikeService`` — класс-хендлер, получающий репозиторий лайков через
конструктор.
'''

from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import NotFoundError
from app.models.article import Article
from app.models.user import User
from app.repositories.likes import LikeRepository
from app.schemas.common import Page
from app.schemas.like import LikeRead, LikeReadList
from app.services.common import Service, db_error


class LikeService(Service):
    '''Хендлер лайков статей.'''

    def __init__(
        self,
        db: AsyncSession,
        likes: LikeRepository,
    ) -> None:
        '''Сохраняет репозиторий лайков.'''
        super().__init__(db)
        self._likes = likes

    async def like_article(
        self,
        article_id: int,
        user: User,
    ) -> tuple[LikeRead, bool]:
        '''Ставит лайк статье и возвращает ``(лайк, создан_ли_сейчас)``.

        Операция идемпотентна: повторный лайк возвращает уже существующий,
        поэтому флаг ``created`` позволяет эндпоинту выбрать код ответа
        200 (уже есть) или 201 (только что создан).
        '''
        try:
            article_exists = await self.exists(Article, article_id)

        except SQLAlchemyError as exc:
            raise db_error(exc) from exc

        if not article_exists:
            raise NotFoundError('Статья не найдена')

        try:
            existing = await self._likes.get(article_id, user.id)

        except SQLAlchemyError as exc:
            raise db_error(exc) from exc

        if existing is not None:
            return LikeRead.model_validate(existing), False

        try:
            like = await self._likes.create(article_id, user)

        except SQLAlchemyError as exc:
            raise db_error(exc) from exc

        return LikeRead.model_validate(like), True

    async def unlike_article(
        self, article_id: int, user: User
    ) -> None:
        '''Снимает лайк со статьи.

        Если лайка не было, операция завершается успешно без ошибки, так как
        конечное состояние «лайка нет» достигнуто.
        '''
        try:
            article_exists = await self.exists(Article, article_id)

        except SQLAlchemyError as exc:
            raise db_error(exc) from exc

        if not article_exists:
            raise NotFoundError('Статья не найдена')

        try:
            like = await self._likes.get(article_id, user.id)

        except SQLAlchemyError as exc:
            raise db_error(exc) from exc

        if like is not None:
            try:
                await self._likes.delete(like)

            except SQLAlchemyError as exc:
                raise db_error(exc) from exc

    async def list_likes(
        self,
        article_id: int,
        page: int,
        size: int,
    ) -> Page[LikeRead]:
        '''Список лайков статьи с пагинацией.'''
        try:
            article_exists = await self.exists(Article, article_id)

        except SQLAlchemyError as exc:
            raise db_error(exc) from exc

        if not article_exists:
            raise NotFoundError('Статья не найдена')

        try:
            items, total, pages = await self._likes.list_likes(
                article_id, page, size
            )

        except SQLAlchemyError as exc:
            raise db_error(exc) from exc

        result = LikeReadList.model_validate({'items': items})

        return Page(
            items=result.items,
            total=total,
            page=page,
            size=size,
            pages=pages,
        )
