'''Схемы категорий.'''

from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field

from app.schemas.common import StrippedStr


class CategoryCreate(BaseModel):
    '''Данные для создания категории.'''

    name: StrippedStr = Field(max_length=200)


class CategoryUpdate(BaseModel):
    '''Данные для обновления категории (единственное поле обязательно).'''

    name: StrippedStr = Field(max_length=200)


class CategoryRead(BaseModel):
    '''Представление категории (колонки таблицы).'''

    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    created_at: datetime


class CategoryReadList(BaseModel):
    '''Список категорий.

    Используется как валидатор списка: ``model_validate`` принимает
    ORM-объекты и возвращает готовый список схем.
    '''

    items: list[CategoryRead]
