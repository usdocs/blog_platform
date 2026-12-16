'''Схемы пользователя.'''

from datetime import datetime
from typing import Annotated

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    field_validator,
)
from pydantic.types import StringConstraints

from app.core.enums import UserRole
from app.schemas.common import StrippedStr, check_password_strength

# Логин: тот же стрип, что и у остальных текстов, но не короче трёх
# символов — минимум, который позволяет различать пользователей и не
# даёт регистрироваться «в одну букву», засоряя список авторов.
UsernameStr = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=3)
]


class UserCreate(BaseModel):
    '''Данные для регистрации пользователя.'''

    username: UsernameStr = Field(max_length=150)
    first_name: StrippedStr = Field(max_length=150)
    last_name: StrippedStr = Field(max_length=150)

    # Пароль: 8-128 символов, без пробелов; хотя бы одна заглавная
    # и одна строчная буква (любого алфавита), один спецсимвол и одна
    # цифра (проверяет валидатор ниже).
    password: str = Field(min_length=8, max_length=128)

    @field_validator('password')
    @classmethod
    def check_password(cls, value: str) -> str:
        return check_password_strength(value)


class UserRead(BaseModel):
    '''Публичное представление пользователя (колонки таблицы).'''

    model_config = ConfigDict(from_attributes=True)

    id: int
    username: str
    first_name: str
    last_name: str
    role: UserRole
    created_at: datetime


class UserMe(BaseModel):
    '''Профиль текущего пользователя (личный кабинет).

    ``from_attributes`` читает колонки ORM-модели, ``validate_assignment``
    проверяет вычисляемое поле при заполнении сервисом.

    ``articles_count`` не является колонкой пользователя, поэтому не
    обязательно при чтении колонок и заполняется вручную.
    '''

    model_config = ConfigDict(
        from_attributes=True, validate_assignment=True
    )

    id: int
    username: str
    first_name: str
    last_name: str
    role: UserRole
    created_at: datetime
    articles_count: int = 0
