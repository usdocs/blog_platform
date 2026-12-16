'''Эндпоинты комментариев (CRUD) и их модерации.'''

from fastapi import APIRouter, Query, Response, status

from app.api.exceptions import to_http_exception
from app.core.dependencies import (
    CommentServiceDep,
    CurrentUser,
    ModeratorUser,
    OptionalUser,
)
from app.core.enums import CommentStatus
from app.core.exceptions import DomainError
from app.schemas.comment import (
    CommentCreate,
    CommentModerate,
    CommentRead,
    CommentUpdate,
)
from app.schemas.common import Page

router = APIRouter(tags=['comments'])


@router.get('/articles/{article_id}/comments',
            response_model=Page[CommentRead])
async def list_comments(
    article_id: int,
    user: OptionalUser,
    service: CommentServiceDep,
    # Пагинация: страница от 1; размер 20 по умолчанию, максимум 100.
    page: int = Query(1, ge=1),
    size: int = Query(20, ge=1, le=100),
    comment_status: CommentStatus | None = Query(None, alias='status'),
) -> Page[CommentRead]:
    '''Список комментариев статьи.'''
    try:
        return await service.list_comments(
            article_id, user, page, size, comment_status,
        )

    except DomainError as exc:
        raise to_http_exception(exc) from exc


@router.post(
    '/articles/{article_id}/comments',
    response_model=CommentRead,
    status_code=status.HTTP_201_CREATED,
)
async def create_comment(
    article_id: int,
    data: CommentCreate,
    user: CurrentUser,
    service: CommentServiceDep,
    response: Response,
) -> CommentRead:
    '''Добавление комментария авторизованным пользователем.

    При 201 Created URI комментария возвращается в ``Location``.
    '''
    try:
        comment = await service.create_comment(article_id, user, data)

    except DomainError as exc:
        raise to_http_exception(exc) from exc

    response.headers['Location'] = f'/api/v1/comments/{comment.id}'
    return comment


@router.get('/comments/{comment_id}', response_model=CommentRead)
async def read_comment(
    comment_id: int,
    user: OptionalUser,
    service: CommentServiceDep,
) -> CommentRead:
    '''Получение комментария по идентификатору.'''
    try:
        return await service.read_comment(comment_id, user)

    except DomainError as exc:
        raise to_http_exception(exc) from exc


@router.patch('/comments/{comment_id}', response_model=CommentRead)
async def update_comment(
    comment_id: int,
    data: CommentUpdate,
    user: CurrentUser,
    service: CommentServiceDep,
) -> CommentRead:
    '''Редактирование собственного комментария.'''
    try:
        return await service.update_comment(comment_id, user, data)

    except DomainError as exc:
        raise to_http_exception(exc) from exc


@router.delete('/comments/{comment_id}',
               status_code=status.HTTP_204_NO_CONTENT)
async def delete_comment(
    comment_id: int,
    user: CurrentUser,
    service: CommentServiceDep,
) -> None:
    '''Удаление комментария автором, модератором или администратором.'''
    try:
        return await service.delete_comment(comment_id, user)

    except DomainError as exc:
        raise to_http_exception(exc) from exc


@router.patch('/comments/{comment_id}/moderate', response_model=CommentRead)
async def moderate_comment(
    comment_id: int,
    data: CommentModerate,
    moderator: ModeratorUser,
    service: CommentServiceDep,
) -> CommentRead:
    '''Модерация комментария: одобрение или отклонение.'''
    try:
        return await service.moderate_comment(comment_id, data)

    except DomainError as exc:
        raise to_http_exception(exc) from exc
