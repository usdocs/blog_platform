'''Эндпоинты лайков статей.'''

from fastapi import APIRouter, Query, Response, status

from app.api.exceptions import to_http_exception
from app.core.dependencies import CurrentUser, LikeServiceDep
from app.core.exceptions import DomainError
from app.schemas.common import Page
from app.schemas.like import LikeRead

router = APIRouter(tags=['likes'])


@router.post('/articles/{article_id}/like', response_model=LikeRead)
async def like_article(
    article_id: int,
    user: CurrentUser,
    service: LikeServiceDep,
    response: Response,
) -> LikeRead:
    '''Поставить лайк статье.

    Операция идемпотентна: повторный лайк возвращает уже существующий,
    поэтому код ответа 200 (уже есть) или 201 (только что создан).
    '''
    try:
        like, created = await service.like_article(article_id, user)

    except DomainError as exc:
        raise to_http_exception(exc) from exc

    if created:
        response.status_code = status.HTTP_201_CREATED
        response.headers['Location'] = (
            f'/api/v1/articles/{article_id}/likes/{like.id}'
        )
    return like


@router.delete(
    '/articles/{article_id}/like',
    status_code=status.HTTP_204_NO_CONTENT
)
async def unlike_article(
    article_id: int,
    user: CurrentUser,
    service: LikeServiceDep,
) -> None:
    '''Снять лайк со статьи.'''
    try:
        return await service.unlike_article(article_id, user)

    except DomainError as exc:
        raise to_http_exception(exc) from exc


@router.get('/articles/{article_id}/likes', response_model=Page[LikeRead])
async def list_likes(
    article_id: int,
    service: LikeServiceDep,
    # Пагинация: страница от 1; размер 20 по умолчанию, максимум 100.
    page: int = Query(1, ge=1),
    size: int = Query(20, ge=1, le=100),
) -> Page[LikeRead]:
    '''Список лайков статьи с пагинацией.'''
    try:
        return await service.list_likes(article_id, page, size)

    except DomainError as exc:
        raise to_http_exception(exc) from exc
