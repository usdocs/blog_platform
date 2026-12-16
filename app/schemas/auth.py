'''Схемы аутентификации.'''

from pydantic import BaseModel, Field, field_validator

from app.schemas.common import check_password_strength


class LoginRequest(BaseModel):
    '''Данные для входа (аутентификации).'''

    username: str = Field(min_length=1, max_length=150)
    password: str = Field(min_length=1, max_length=128)


class TokenPair(BaseModel):
    '''Пара токенов: access и refresh.'''

    access_token: str
    refresh_token: str
    token_type: str = 'bearer'


class RefreshRequest(BaseModel):
    '''Запрос на обновление токена.'''

    refresh_token: str


class ChangePasswordRequest(BaseModel):
    '''Запрос на смену пароля.'''

    old_password: str = Field(min_length=1, max_length=128)

    # Новый пароль: те же требования сложности, что при регистрации.
    new_password: str = Field(min_length=8, max_length=128)

    @field_validator('new_password')
    @classmethod
    def check_new_password(cls, value: str) -> str:
        return check_password_strength(value)
