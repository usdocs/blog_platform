'''Схемы статей.'''

from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.core.enums import ArticleStatus, Sentiment
from app.schemas.common import StrippedStr


class ArticleCreate(BaseModel):
    '''Данные для создания статьи.

    ``sentiment`` и ``age_rating`` не принимаются от клиента —
    они вычисляются автоматически сервисом модерации.
    '''

    title: StrippedStr = Field(max_length=200)
    content: StrippedStr = Field(max_length=100_000)
    category_id: int
    status: ArticleStatus = ArticleStatus.draft


class ArticleUpdate(BaseModel):
    '''Данные для обновления статьи (хотя бы одно поле обязательно).'''

    title: StrippedStr | None = Field(default=None, max_length=200)
    content: StrippedStr | None = Field(default=None, max_length=100_000)
    category_id: int | None = None
    status: ArticleStatus | None = None

    @model_validator(mode='after')
    def require_any_field(self):
        if (
            self.title is None
            and self.content is None
            and self.category_id is None
            and self.status is None
        ):
            raise ValueError('Не передано ни одного поля для изменения')

        return self


class ArticleRead(BaseModel):
    '''Представление статьи.

    ``from_attributes`` читает колонки ORM-модели, ``validate_assignment``
    проверяет вычисляемые поля при заполнении сериализатором.

    ``category_name`` и ``author_username`` не являются колонками статьи,
    поэтому не обязательны при чтении колонок и заполняются вручную.
    '''

    model_config = ConfigDict(
        from_attributes=True,
        validate_assignment=True,
    )

    id: int
    title: str
    content: str
    status: ArticleStatus
    sentiment: Sentiment
    age_rating: int
    category_id: int
    author_id: int
    created_at: datetime
    updated_at: datetime
    category_name: str = ''
    author_username: str = ''


class ArticleStatistics(BaseModel):
    '''Статистика статьи (лайки и комментарии).'''

    article_id: int
    likes_count: int
    comments_count: int
