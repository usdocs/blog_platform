'''Доступ к данным пользователей.'''

from typing import cast

from sqlalchemy import select

from app.core.enums import UserRole
from app.models.user import User
from app.repositories.base import BaseRepository


class UserRepository(BaseRepository):
    '''Репозиторий пользователей: поиск по логину и создание.'''

    async def get_by_username(self, username: str) -> User | None:
        '''Возвращает пользователя по логину или ``None``.'''
        stmt = select(User).where(User.username == username)
        result = await self._scalar(stmt)
        return cast(User | None, result)

    async def create(
        self,
        *,
        username: str,
        first_name: str,
        last_name: str,
        password_hash: str,
        role: UserRole,
    ) -> User:
        '''Создаёт пользователя и возвращает его (с идентификатором из БД).'''
        user = User(
            username=username,
            first_name=first_name,
            last_name=last_name,
            password_hash=password_hash,
            role=role,
        )
        await self.add(user)
        return user
