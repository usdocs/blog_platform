'''Эндпоинты категорий статей (CRUD).'''

from fastapi import APIRouter, Query, Response, status

from app.api.exceptions import to_http_exception
from app.core.dependencies import AdminUser, CategoryServiceDep
from app.core.exceptions import DomainError
from app.schemas.category import CategoryCreate, CategoryRead, CategoryUpdate
from app.schemas.common import Page

router = APIRouter(prefix='/categories', tags=['categories'])


@router.get('', response_model=Page[CategoryRead])
async def list_categories(
    service: CategoryServiceDep,
    # Пагинация: страница от 1; размер 20 по умолчанию, максимум 100.
    page: int = Query(1, ge=1),
    size: int = Query(20, ge=1, le=100),
    search: str | None = Query(None, description='Поиск по названию'),
) -> Page[CategoryRead]:
    '''Список категорий с пагинацией и поиском по названию.'''
    try:
        return await service.list_categories(page, size, search)

    except DomainError as exc:
        raise to_http_exception(exc) from exc


@router.post(
    '',
    response_model=CategoryRead,
    status_code=status.HTTP_201_CREATED,
)
async def create_category(
    data: CategoryCreate,
    admin: AdminUser,
    service: CategoryServiceDep,
    response: Response,
) -> CategoryRead:
    '''Создание категории (только администратор).

    При 201 Created URI категории возвращается в ``Location``.
    '''
    try:
        category = await service.create_category(data)

    except DomainError as exc:
        raise to_http_exception(exc) from exc

    response.headers['Location'] = f'/api/v1/categories/{category.id}'
    return category


@router.get('/{category_id}', response_model=CategoryRead)
async def read_category(
    category_id: int, service: CategoryServiceDep
) -> CategoryRead:
    '''Получение категории по идентификатору.'''
    try:
        return await service.read_category(category_id)

    except DomainError as exc:
        raise to_http_exception(exc) from exc


@router.patch('/{category_id}', response_model=CategoryRead)
async def update_category(
    category_id: int,
    data: CategoryUpdate,
    admin: AdminUser,
    service: CategoryServiceDep,
) -> CategoryRead:
    '''Обновление категории (только администратор).'''
    try:
        return await service.update_category(category_id, data)

    except DomainError as exc:
        raise to_http_exception(exc) from exc


@router.delete('/{category_id}', status_code=status.HTTP_204_NO_CONTENT)
async def delete_category(
    category_id: int,
    admin: AdminUser,
    service: CategoryServiceDep,
) -> None:
    '''Удаление категории (только администратор).'''
    try:
        return await service.delete_category(category_id)

    except DomainError as exc:
        raise to_http_exception(exc) from exc
