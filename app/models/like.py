'''Модель лайка статьи.'''

from typing import TYPE_CHECKING

from sqlalchemy import ForeignKey, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, TimestampMixin

if TYPE_CHECKING:
    from app.models.article import Article
    from app.models.user import User


class Like(Base, TimestampMixin):
    '''Лайк пользователя статье.

    Пользователь может поставить не более одного лайка одной статье —
    это гарантируется уникальным ограничением ``(article_id, user_id)``.
    '''

    __tablename__ = 'likes'
    __table_args__ = (
        UniqueConstraint(
            'article_id',
            'user_id',
            name='uq_likes_article_user',
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    article_id: Mapped[int] = mapped_column(
        ForeignKey('articles.id', ondelete='CASCADE'),
        index=True,
        nullable=False,
    )
    user_id: Mapped[int] = mapped_column(
        ForeignKey('users.id', ondelete='CASCADE'),
        index=True,
        nullable=False,
    )

    article: Mapped['Article'] = relationship(back_populates='likes')
    user: Mapped['User'] = relationship(back_populates='likes')
