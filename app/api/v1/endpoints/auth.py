'''Эндпоинты аутентификации: регистрация, вход, обновление токена,
смена пароля.'''

from fastapi import APIRouter, Response, status

from app.api.exceptions import to_http_exception
from app.core.dependencies import AuthServiceDep, CurrentUser
from app.core.exceptions import DomainError
from app.schemas.auth import (
    ChangePasswordRequest,
    LoginRequest,
    RefreshRequest,
    TokenPair,
)
from app.schemas.user import UserCreate, UserRead

router = APIRouter(prefix='/auth', tags=['auth'])


@router.post(
    '/register',
    response_model=UserRead,
    status_code=status.HTTP_201_CREATED,
)
async def register(
    data: UserCreate,
    service: AuthServiceDep,
    response: Response,
) -> UserRead:
    '''Регистрация нового пользователя.

    При 201 Created URI созданного профиля возвращается в ``Location``.
    '''
    try:
        user = await service.register(data)

    except DomainError as exc:
        raise to_http_exception(exc) from exc

    response.headers['Location'] = f'/api/v1/users/{user.id}'
    return user


@router.post('/login', response_model=TokenPair)
async def login(data: LoginRequest, service: AuthServiceDep) -> TokenPair:
    '''Аутентификация: выдаёт пару access/refresh токенов.'''
    try:
        return await service.login(data)

    except DomainError as exc:
        raise to_http_exception(exc) from exc


@router.post('/refresh', response_model=TokenPair)
async def refresh(data: RefreshRequest, service: AuthServiceDep) -> TokenPair:
    '''Обновление токенов по refresh-токену.'''
    try:
        return await service.refresh(data)

    except DomainError as exc:
        raise to_http_exception(exc) from exc


@router.post('/change-password', status_code=status.HTTP_204_NO_CONTENT)
async def change_password(
    data: ChangePasswordRequest,
    user: CurrentUser,
    service: AuthServiceDep,
) -> None:
    '''Смена пароля текущего пользователя.'''
    try:
        return await service.change_password(user, data)

    except DomainError as exc:
        raise to_http_exception(exc) from exc
