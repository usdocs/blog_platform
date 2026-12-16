'''Бизнес-логика личного кабинета.

``UserService`` — класс-хендлер, получающий репозитории пользователей
и статей через конструктор.
'''

from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.article import Article
from app.models.user import User
from app.repositories.articles import ArticleRepository
from app.repositories.users import UserRepository
from app.schemas.article import ArticleRead
from app.schemas.common import Page
from app.schemas.user import UserMe
from app.services.articles import serialize_articles
from app.services.common import Service, db_error


class UserService(Service):
    '''Хендлер личного кабинета: профиль и статьи пользователя.'''

    def __init__(
        self,
        db: AsyncSession,
        users: UserRepository,
        articles: ArticleRepository,
    ) -> None:
        '''Сохраняет репозитории пользователей и статей.'''
        super().__init__(db)
        self._users = users
        self._articles = articles

    async def read_me(self, user: User) -> UserMe:
        '''Профиль текущего пользователя плюс количество его статей.

        Счётчик статей нужен фронтенду, чтобы показать статистику сразу,
        не делая лишний запрос.
        '''
        try:
            articles_count = await self._articles.count_by_author(user.id)

        except SQLAlchemyError as exc:
            raise db_error(exc) from exc

        data = UserMe.model_validate(user)
        data.articles_count = articles_count

        return data

    async def read_my_articles(
        self, user: User, page: int, size: int
    ) -> Page[ArticleRead]:
        '''Статьи текущего пользователя (включая черновики), с пагинацией.

        В отличие от публичного списка, здесь нет фильтра по статусу: автор
        видит все свои статьи независимо от того, опубликованы они или нет.
        '''
        try:
            items, total, pages = await self._articles.list_articles(
                page, size, filters=[Article.author_id == user.id],
            )

        except SQLAlchemyError as exc:
            raise db_error(exc) from exc

        result = serialize_articles(items)

        return Page(
            items=result, total=total, page=page, size=size, pages=pages
        )
