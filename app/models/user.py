'''Модель пользователя.'''

from typing import TYPE_CHECKING

from sqlalchemy import Enum, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.enums import UserRole
from app.db.base import Base, TimestampMixin

if TYPE_CHECKING:
    from app.models.article import Article
    from app.models.comment import Comment
    from app.models.like import Like


class User(Base, TimestampMixin):
    '''Пользователь платформы.

    Хранит учётные данные (логин, хеш пароля), персональные данные
    (имя, фамилия) и уровень прав (роль).
    '''

    __tablename__ = 'users'

    id: Mapped[int] = mapped_column(primary_key=True)
    username: Mapped[str] = mapped_column(
        String(150), unique=True, index=True, nullable=False
    )
    first_name: Mapped[str] = mapped_column(String(150), nullable=False)
    last_name: Mapped[str] = mapped_column(String(150), nullable=False)
    # Хеш пароля (Argon2). Сам пароль в открытом виде никогда не хранится.
    password_hash: Mapped[str] = mapped_column(String(255), nullable=False)
    role: Mapped[UserRole] = mapped_column(
        Enum(UserRole, native_enum=False, length=20),
        nullable=False,
        default=UserRole.user,
    )

    # Связи: статьи, комментарии и лайки пользователя
    articles: Mapped[list['Article']] = relationship(
        back_populates='author', cascade='all, delete-orphan'
    )
    comments: Mapped[list['Comment']] = relationship(
        back_populates='author', cascade='all, delete-orphan'
    )
    likes: Mapped[list['Like']] = relationship(
        back_populates='user', cascade='all, delete-orphan'
    )
