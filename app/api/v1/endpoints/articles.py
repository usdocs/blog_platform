'''Эндпоинты статей (CRUD, фильтры, пагинация, статистика).'''

from fastapi import APIRouter, Query, status

from app.api.exceptions import to_http_exception
from app.core.dependencies import ArticleServiceDep, CurrentUser, OptionalUser
from app.core.enums import ArticleStatus, Sentiment
from app.core.exceptions import DomainError
from app.schemas.article import (
    ArticleCreate,
    ArticleRead,
    ArticleStatistics,
    ArticleUpdate,
)
from app.schemas.common import Page

router = APIRouter(prefix='/articles', tags=['articles'])


@router.get('', response_model=Page[ArticleRead])
async def list_articles(
    user: OptionalUser,
    service: ArticleServiceDep,
    # Пагинация: страница от 1; размер 20 по умолчанию, максимум 100.
    page: int = Query(1, ge=1),
    size: int = Query(20, ge=1, le=100),
    category_id: int | None = Query(None, description='Фильтр по категории'),
    author_id: int | None = Query(None, description='Фильтр по автору'),
    article_status: ArticleStatus | None = Query(None, alias='status'),
    sentiment: Sentiment | None = Query(
        None, description='Фильтр по тональности'),
    age_rating: int | None = Query(
        None, description='Фильтр по возрастному рейтингу'),
    search: str | None = Query(
        None, description='Поиск по названию и контенту'),
) -> Page[ArticleRead]:
    '''Список статей с фильтрами и пагинацией.'''
    try:
        return await service.list_articles(
            user,
            page,
            size,
            category_id=category_id,
            author_id=author_id,
            article_status=article_status,
            sentiment=sentiment,
            age_rating=age_rating,
            search=search,
        )

    except DomainError as exc:
        raise to_http_exception(exc) from exc


@router.post(
    '',
    response_model=ArticleRead,
    status_code=status.HTTP_201_CREATED,
)
async def create_article(
    data: ArticleCreate,
    user: CurrentUser,
    service: ArticleServiceDep,
) -> ArticleRead:
    '''Создание статьи авторизованным пользователем.'''
    try:
        return await service.create_article(user, data)

    except DomainError as exc:
        raise to_http_exception(exc) from exc


@router.get('/{article_id}', response_model=ArticleRead)
async def read_article(
    article_id: int,
    user: OptionalUser,
    service: ArticleServiceDep,
) -> ArticleRead:
    '''Получение статьи по идентификатору.'''
    try:
        return await service.read_article(user, article_id)

    except DomainError as exc:
        raise to_http_exception(exc) from exc


@router.patch('/{article_id}', response_model=ArticleRead)
async def update_article(
    article_id: int,
    data: ArticleUpdate,
    user: CurrentUser,
    service: ArticleServiceDep,
) -> ArticleRead:
    '''Обновление статьи автором или администратором.'''
    try:
        return await service.update_article(user, article_id, data)

    except DomainError as exc:
        raise to_http_exception(exc) from exc


@router.delete('/{article_id}', status_code=status.HTTP_204_NO_CONTENT)
async def delete_article(
    article_id: int,
    user: CurrentUser,
    service: ArticleServiceDep,
) -> None:
    '''Удаление статьи автором или администратором.'''
    try:
        return await service.delete_article(user, article_id)

    except DomainError as exc:
        raise to_http_exception(exc) from exc


@router.get('/{article_id}/statistics', response_model=ArticleStatistics)
async def article_statistics(
    article_id: int,
    service: ArticleServiceDep,
) -> ArticleStatistics:
    '''Статистика статьи: количество лайков и комментариев.'''
    try:
        return await service.article_statistics(article_id)

    except DomainError as exc:
        raise to_http_exception(exc) from exc
