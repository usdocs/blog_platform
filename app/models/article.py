'''Модель статьи (публикации).'''

from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import (
    DateTime,
    Enum,
    ForeignKey,
    Integer,
    String,
    Text,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.enums import ArticleStatus, Sentiment
from app.db.base import Base, TimestampMixin

if TYPE_CHECKING:
    from app.models.category import Category
    from app.models.comment import Comment
    from app.models.like import Like
    from app.models.user import User


class Article(Base, TimestampMixin):
    '''Статья блога.

    Может быть черновиком или опубликованной, привязана к категории
    и автору. Поля ``sentiment`` и ``age_rating`` заполняются автоматически
    сервисом модерации на основе содержания статьи.
    '''

    __tablename__ = 'articles'

    id: Mapped[int] = mapped_column(primary_key=True)
    title: Mapped[str] = mapped_column(String(200), index=True, nullable=False)
    content: Mapped[str] = mapped_column(Text, nullable=False)
    category_id: Mapped[int] = mapped_column(
        ForeignKey('categories.id', ondelete='RESTRICT'),
        index=True,
        nullable=False,
    )
    author_id: Mapped[int] = mapped_column(
        ForeignKey('users.id', ondelete='CASCADE'),
        index=True,
        nullable=False,
    )
    status: Mapped[ArticleStatus] = mapped_column(
        Enum(ArticleStatus, native_enum=False, length=20),
        nullable=False,
        default=ArticleStatus.draft,
    )
    # Тональность содержания (определяется ИИ-моделью)
    sentiment: Mapped[Sentiment] = mapped_column(
        Enum(Sentiment, native_enum=False, length=20), nullable=False
    )
    # Возрастное ограничение (минимальный возраст), 0 — без ограничений
    age_rating: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
        nullable=False,
    )

    category: Mapped['Category'] = relationship(back_populates='articles')
    author: Mapped['User'] = relationship(back_populates='articles')
    comments: Mapped[list['Comment']] = relationship(
        back_populates='article', cascade='all, delete-orphan'
    )
    likes: Mapped[list['Like']] = relationship(
        back_populates='article', cascade='all, delete-orphan'
    )
