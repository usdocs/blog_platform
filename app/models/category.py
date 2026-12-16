'''Модель категории статей.'''

from typing import TYPE_CHECKING

from sqlalchemy import String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, TimestampMixin

if TYPE_CHECKING:
    from app.models.article import Article


class Category(Base, TimestampMixin):
    '''Категория, к которой относятся статьи.'''

    __tablename__ = 'categories'

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(
        String(200), unique=True, index=True, nullable=False
    )

    # Без cascade: ``RESTRICT`` на внешнем ключе статей не отдаёт удалить
    # категорию с контентом, и статьи остаются целыми.
    articles: Mapped[list['Article']] = relationship(back_populates='category')
