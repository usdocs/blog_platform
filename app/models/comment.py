'''Модель комментария к статье.'''

from typing import TYPE_CHECKING

from sqlalchemy import Enum, ForeignKey, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.enums import CommentStatus
from app.db.base import Base, TimestampMixin

if TYPE_CHECKING:
    from app.models.article import Article
    from app.models.user import User


class Comment(Base, TimestampMixin):
    '''Комментарий пользователя к статье.

    Проходит модерацию: новый комментарий имеет статус ``pending``,
    модератор может одобрить или отклонить его.
    '''

    __tablename__ = 'comments'

    id: Mapped[int] = mapped_column(primary_key=True)
    text: Mapped[str] = mapped_column(Text, nullable=False)
    article_id: Mapped[int] = mapped_column(
        ForeignKey('articles.id', ondelete='CASCADE'),
        index=True,
        nullable=False,
    )
    author_id: Mapped[int] = mapped_column(
        ForeignKey('users.id', ondelete='CASCADE'),
        index=True,
        nullable=False,
    )
    status: Mapped[CommentStatus] = mapped_column(
        Enum(CommentStatus, native_enum=False, length=20),
        nullable=False,
        default=CommentStatus.pending,
    )

    article: Mapped['Article'] = relationship(back_populates='comments')
    author: Mapped['User'] = relationship(back_populates='comments')
