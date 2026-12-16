'''Базовый класс моделей и общие миксины.'''

from datetime import datetime
from typing import ClassVar, Protocol

from sqlalchemy import DateTime, func
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column
from sqlalchemy.orm.attributes import InstrumentedAttribute


class Base(DeclarativeBase):
    '''Базовый класс для всех ORM-моделей проекта.'''


class HasIntId(Protocol):
    '''ORM-модель с числовым идентификатором.

    Контракт нужен обобщённым операциям доступа к данным: выборке по
    идентификатору и ``EXISTS``-проверке, которые обращаются к колонке
    ``id``. У всех моделей проекта она объявлена первичным ключом.
    '''

    id: ClassVar[InstrumentedAttribute[int]]


class TimestampMixin:
    '''Миксин, добавляющий дату создания записи.'''

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )
