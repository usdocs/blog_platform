'''Бизнес-логика комментариев: CRUD и модерация.

``CommentService`` — класс-хендлер, получающий репозиторий комментариев
через конструктор.
'''

from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.sql.elements import ColumnElement

from app.core.enums import CommentStatus
from app.core.exceptions import NotFoundError, PermissionDeniedError
from app.models.article import Article
from app.models.comment import Comment
from app.models.user import User
from app.repositories.comments import CommentRepository
from app.schemas.comment import (
    CommentCreate,
    CommentModerate,
    CommentRead,
    CommentUpdate,
)
from app.schemas.common import Page
from app.services.common import Service, db_error, is_privileged_user


def serialize_comment(comment: Comment) -> CommentRead:
    '''Преобразует ORM-комментарий в схему ответа.

    Колонки читаются через ``from_attributes``, затем заполняется логин
    автора — он не является колонкой комментария.
    '''
    data = CommentRead.model_validate(comment)
    data.author_username = comment.author.username
    return data


class CommentService(Service):
    '''Хендлер комментариев: CRUD и модерация.'''

    def __init__(self, db: AsyncSession, comments: CommentRepository) -> None:
        '''Сохраняет репозиторий комментариев.'''
        super().__init__(db)
        self._comments = comments

    async def _get_comment_or_404(self, comment_id: int) -> Comment:
        '''Возвращает комментарий вместе с автором или поднимает 404.'''
        comment = await self._comments.get_with_author(comment_id)
        if comment is None:
            raise NotFoundError('Комментарий не найден')

        return comment

    async def list_comments(
        self,
        article_id: int,
        user: User | None,
        page: int,
        size: int,
        comment_status: CommentStatus | None = None,
    ) -> Page[CommentRead]:
        '''Список комментариев статьи с пагинацией.

        Обычные пользователи видят только одобренные комментарии, модераторы
        и администраторы — все, с возможностью фильтра по статусу модерации.
        '''
        try:
            article_exists = await self.exists(Article, article_id)

        except SQLAlchemyError as exc:
            raise db_error(exc) from exc

        if not article_exists:
            raise NotFoundError('Статья не найдена')

        if not is_privileged_user(user):
            comment_status = CommentStatus.approved

        filters: list[ColumnElement[bool]] = [
            Comment.article_id == article_id
        ]

        if comment_status is not None:
            filters.append(Comment.status == comment_status)

        try:
            items, total, pages = await self._comments.list_comments(
                page, size, filters=filters
            )

        except SQLAlchemyError as exc:
            raise db_error(exc) from exc

        result = [serialize_comment(c) for c in items]

        return Page(
            items=result, total=total, page=page, size=size, pages=pages
        )

    async def create_comment(
        self,
        article_id: int,
        user: User,
        data: CommentCreate,
    ) -> CommentRead:
        '''Добавляет комментарий (со статусом ``pending``).

        Новый комментарий станет видимым только после одобрения модератором.

        Проверка существования статьи нужна ради 404: без неё комментарий
        с несуществующим ``article_id`` дошёл бы до INSERT и упал бы на
        внешнем ключе как ``IntegrityError``.
        '''
        try:
            article_exists = await self.exists(Article, article_id)

        except SQLAlchemyError as exc:
            raise db_error(exc) from exc

        if not article_exists:
            raise NotFoundError('Статья не найдена')

        try:
            comment = await self._comments.create(
                text=data.text,
                article_id=article_id,
                author=user,
                status=CommentStatus.pending,
            )

        except SQLAlchemyError as exc:
            raise db_error(exc) from exc

        return serialize_comment(comment)

    async def read_comment(
        self,
        comment_id: int,
        user: User | None,
    ) -> CommentRead:
        '''Возвращает комментарий по идентификатору.

        Неодобренные комментарии видны только автору, модератору и админу.
        '''
        try:
            comment = await self._get_comment_or_404(comment_id)

        except SQLAlchemyError as exc:
            raise db_error(exc) from exc

        if comment.status != CommentStatus.approved:
            if user is None or (
                user.id != comment.author_id
                and not is_privileged_user(user)
            ):
                raise NotFoundError('Комментарий не найден')

        return serialize_comment(comment)

    async def update_comment(
        self,
        comment_id: int,
        user: User,
        data: CommentUpdate,
    ) -> CommentRead:
        '''Редактирует собственный комментарий (или от имени модератора).

        После редактирования комментарий снова переводится в статус
        ``pending``, потому что изменённый текст должен пройти модерацию
        заново.
        '''
        try:
            comment = await self._get_comment_or_404(comment_id)

        except SQLAlchemyError as exc:
            raise db_error(exc) from exc

        if user.id != comment.author_id and not is_privileged_user(user):
            raise PermissionDeniedError('Недостаточно прав')

        try:
            comment = await self._comments.update(
                comment, text=data.text, status=CommentStatus.pending
            )

        except SQLAlchemyError as exc:
            raise db_error(exc) from exc

        return serialize_comment(comment)

    async def delete_comment(
        self,
        comment_id: int,
        user: User,
    ) -> None:
        '''Удаляет комментарий (автор, модератор или администратор).'''
        try:
            comment = await self._get_comment_or_404(comment_id)

        except SQLAlchemyError as exc:
            raise db_error(exc) from exc

        if user.id != comment.author_id and not is_privileged_user(user):
            raise PermissionDeniedError('Недостаточно прав')

        try:
            await self._comments.delete(comment)

        except SQLAlchemyError as exc:
            raise db_error(exc) from exc

    async def moderate_comment(
        self,
        comment_id: int,
        data: CommentModerate,
    ) -> CommentRead:
        '''Одобряет или отклоняет комментарий (модератор/админ).'''
        try:
            comment = await self._get_comment_or_404(comment_id)

        except SQLAlchemyError as exc:
            raise db_error(exc) from exc

        try:
            comment = await self._comments.update(
                comment, status=data.status
            )

        except SQLAlchemyError as exc:
            raise db_error(exc) from exc

        return serialize_comment(comment)
