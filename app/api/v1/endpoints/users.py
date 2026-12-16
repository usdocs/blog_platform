'''Эндпоинты личного кабинета.'''

from fastapi import APIRouter, Query

from app.api.exceptions import to_http_exception
from app.core.dependencies import CurrentUser, UserServiceDep
from app.core.exceptions import DomainError
from app.schemas.article import ArticleRead
from app.schemas.common import Page
from app.schemas.user import UserMe

router = APIRouter(prefix='/users', tags=['users'])


@router.get('/me', response_model=UserMe)
async def read_me(user: CurrentUser, service: UserServiceDep) -> UserMe:
    '''Личный кабинет: профиль текущего пользователя.'''
    try:
        return await service.read_me(user)

    except DomainError as exc:
        raise to_http_exception(exc) from exc


@router.get('/me/articles', response_model=Page[ArticleRead])
async def read_my_articles(
    user: CurrentUser,
    service: UserServiceDep,
    # Пагинация: страница от 1; размер 20 по умолчанию, максимум 100.
    page: int = Query(1, ge=1),
    size: int = Query(20, ge=1, le=100),
) -> Page[ArticleRead]:
    '''Статьи текущего пользователя (включая черновики).'''
    try:
        return await service.read_my_articles(user, page, size)

    except DomainError as exc:
        raise to_http_exception(exc) from exc
