'''ORM-модели приложения.

Импорт всех моделей здесь необходим, чтобы Alembic (autogenerate) и
``Base.metadata`` «видели» все таблицы проекта.
'''

from app.models.category import Category
from app.models.article import Article
from app.models.comment import Comment
from app.models.like import Like
from app.models.user import User

__all__ = [
    'User',
    'Category',
    'Article',
    'Comment',
    'Like',
]
