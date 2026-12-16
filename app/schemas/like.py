'''Схемы лайков.'''

from datetime import datetime

from pydantic import BaseModel, ConfigDict


class LikeRead(BaseModel):
    '''Представление лайка.'''

    model_config = ConfigDict(from_attributes=True)

    id: int
    article_id: int
    user_id: int
    created_at: datetime


class LikeReadList(BaseModel):
    '''Список лайков.

    Используется как валидатор списка: ``model_validate`` принимает
    ORM-объекты и возвращает готовый список схем.
    '''

    items: list[LikeRead]
