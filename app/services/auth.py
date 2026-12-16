'''Бизнес-логика аутентификации: регистрация, вход, обновление токенов,
смена пароля.

``AuthService`` — класс-хендлер, получающий сессию БД и репозиторий
пользователей через конструктор и внедряемый в эндпоинты через ``Depends``.
Бизнес-логика поднимает доменные исключения.
'''

import asyncio
from typing import cast

from fastapi import HTTPException
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.enums import UserRole
from app.core.exceptions import (
    AuthenticationError,
    BadRequestError,
    ConflictError,
)
from app.core.security import (
    create_access_token,
    create_refresh_token,
    decode_token,
    hash_password,
    verify_password,
)
from app.models.user import User
from app.repositories.users import UserRepository
from app.schemas.auth import (
    ChangePasswordRequest,
    LoginRequest,
    RefreshRequest,
    TokenPair,
)
from app.schemas.user import UserCreate, UserRead
from app.services.common import Service, db_error


class AuthService(Service):
    '''Хендлер аутентификации и управления паролем.'''

    def __init__(self, db: AsyncSession, users: UserRepository) -> None:
        '''Сохраняет сессию и репозиторий пользователей.'''
        super().__init__(db)
        self._users = users

    async def register(self, data: UserCreate) -> UserRead:
        '''Регистрирует пользователя с ролью по умолчанию ``user``.

        Хеширование пароля вынесено в ``asyncio.to_thread``, потому что
        Argon2 — ресурсоёмкая операция и её синхронный вызов заблокировал
        бы event loop.
        '''
        # Отдельная проверка даёт внятный 409 про занятый логин; гонка
        # двух параллельных регистраций завершается на уникальном
        # индексе как общий ``ConflictError``.
        try:
            existing = await self._users.get_by_username(data.username)

        except SQLAlchemyError as exc:
            raise db_error(exc) from exc

        if existing is not None:
            raise ConflictError(
                'Пользователь с таким логином уже существует'
            )

        password_hash = await asyncio.to_thread(
            hash_password, data.password
        )

        try:
            user = await self._users.create(
                username=data.username,
                first_name=data.first_name,
                last_name=data.last_name,
                password_hash=password_hash,
                role=UserRole.user,
            )

        except SQLAlchemyError as exc:
            raise db_error(exc) from exc

        return UserRead.model_validate(user)

    async def login(self, data: LoginRequest) -> TokenPair:
        '''Аутентифицирует пользователя и выдаёт пару токенов.

        Текст ошибки намеренно одинаковый для «нет пользователя» и
        «неверный пароль», чтобы не раскрывать, какой логин зарегистрирован.
        '''
        try:
            user = await self._users.get_by_username(data.username)

        except SQLAlchemyError as exc:
            raise db_error(exc) from exc

        if user is None or not await asyncio.to_thread(
            verify_password, data.password, user.password_hash
        ):
            raise AuthenticationError('Неверный логин или пароль')

        return TokenPair(
            access_token=create_access_token(user.id),
            refresh_token=create_refresh_token(user.id),
        )

    async def refresh(self, data: RefreshRequest) -> TokenPair:
        '''Выдаёт новую пару токенов по валидному refresh-токену.'''
        # ``decode_token`` из модуля безопасности поднимает
        # HTTPException; бизнес-слой переводит её в доменное
        # исключение аутентификации.
        try:
            payload = decode_token(data.refresh_token, 'refresh')

        except HTTPException as exc:
            raise AuthenticationError('Недействительный токен') from exc

        try:
            user_id = int(cast(str, payload['sub']))

        except (KeyError, ValueError) as exc:
            raise AuthenticationError('Недействительный токен') from exc

        try:
            user = await self._users.get_by_id(User, user_id)

        except SQLAlchemyError as exc:
            raise db_error(exc) from exc

        if user is None:
            raise AuthenticationError('Пользователь не найден')

        return TokenPair(
            access_token=create_access_token(user.id),
            refresh_token=create_refresh_token(user.id),
        )

    async def change_password(
        self,
        user: User,
        data: ChangePasswordRequest,
    ) -> None:
        '''Меняет пароль текущего пользователя после проверки старого.

        Требование старого пароля не позволяет сменить пароль чужому
        пользователю даже при перехвате access-токена.
        '''
        if not await asyncio.to_thread(
            verify_password, data.old_password, user.password_hash
        ):
            raise BadRequestError('Неверный текущий пароль')

        new_hash = await asyncio.to_thread(
            hash_password, data.new_password
        )

        try:
            await self._users.update(user, password_hash=new_hash)

        except SQLAlchemyError as exc:
            raise db_error(exc) from exc
