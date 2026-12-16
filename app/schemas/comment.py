'''Схемы комментариев.'''

from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.core.enums import CommentStatus
from app.schemas.common import StrippedStr


class CommentCreate(BaseModel):
    '''Данные для создания комментария.'''

    text: StrippedStr = Field(max_length=5000)


class CommentUpdate(BaseModel):
    '''Данные для редактирования комментария (текст обязателен).'''

    text: StrippedStr = Field(max_length=5000)


class CommentModerate(BaseModel):
    '''Решение модератора по комментарию.

    Разрешены только ``approved`` и ``rejected``: вернуть комментарий в
    ``pending`` через модерацию бессмысленно, поэтому это запрещено
    валидатором.
    '''

    status: CommentStatus = Field(
        description='Новый статус: approved или rejected'
    )

    @field_validator('status')
    @classmethod
    def validate_status(cls, value: CommentStatus) -> CommentStatus:
        if value == CommentStatus.pending:
            raise ValueError(
                'Модерация может установить только approved или rejected'
            )

        return value


class CommentRead(BaseModel):
    '''Представление комментария.

    ``from_attributes`` читает колонки ORM-модели, ``validate_assignment``
    проверяет вычисляемое поле при заполнении сериализатором.

    ``author_username`` не является колонкой комментария, поэтому не
    обязательно при чтении колонок и заполняется вручную.
    '''

    model_config = ConfigDict(
        from_attributes=True, validate_assignment=True
    )

    id: int
    text: str
    article_id: int
    author_id: int
    status: CommentStatus
    created_at: datetime
    author_username: str = ''
