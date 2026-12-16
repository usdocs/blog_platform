'''Бизнес-логика статей: CRUD, фильтры, сериализация и статистика.

``ArticleService`` — класс-хендлер, получающий сессию БД, репозиторий
статей и сервис модерации через конструктор.
'''

from dataclasses import asdict
from typing import Any

from sqlalchemy import func, or_
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.sql.elements import ColumnElement

from app.core.enums import ArticleStatus
from app.core.exceptions import NotFoundError, PermissionDeniedError
from app.models.article import Article
from app.models.category import Category
from app.models.user import User
from app.repositories.articles import ArticleRepository
from app.schemas.article import (
    ArticleCreate,
    ArticleRead,
    ArticleStatistics,
    ArticleUpdate,
)
from app.schemas.common import Page
from app.services.common import (
    Service,
    db_error,
    is_admin,
    is_privileged_user,
)
from app.services.dto import NewArticle
from app.services.moderation import ModerationService


def serialize_article(article: Article) -> ArticleRead:
    '''Преобразует ORM-статью в схему ответа.

    Колонки читаются через ``from_attributes``, затем заполняются имя
    категории и логин автора — они не являются колонками статьи.
    '''
    data = ArticleRead.model_validate(article)
    data.category_name = article.category.name
    data.author_username = article.author.username
    return data


def serialize_articles(articles: list[Article]) -> list[ArticleRead]:
    '''Преобразует список ORM-статей в список схем ответа.'''
    return [serialize_article(article) for article in articles]


class ArticleService(Service):
    '''Хендлер статей: CRUD, фильтры и статистика.'''

    def __init__(
        self,
        db: AsyncSession,
        articles: ArticleRepository,
        moderation: ModerationService,
    ) -> None:
        '''Сохраняет репозиторий статей и сервис модерации.'''
        super().__init__(db)
        self._articles = articles
        self._moderation = moderation

    async def _get_article_or_404(self, article_id: int) -> Article:
        '''Возвращает статью с автором и категорией или поднимает 404.'''
        article = await self._articles.get_with_relations(article_id)
        if article is None:
            raise NotFoundError('Статья не найдена')

        return article

    async def list_articles(
        self,
        user: User | None,
        page: int,
        size: int,
        article_status: ArticleStatus | None = None,
        search: str | None = None,
        **compare_filters: Any,
    ) -> Page[ArticleRead]:
        '''Список статей с фильтрами и пагинацией.

        В ``compare_filters`` передают фильтры сравнения — именованные
        аргументы вида ``category_id=5``. Имя каждого аргумента
        совпадает с колонкой модели, поэтому фильтр превращается в
        условие ``getattr(Article, имя) == значение``; аргументы со
        значением ``None`` пропускаются.

        Статус и поиск вынесены в отдельные параметры: первый фильтруется
        по списку допустимых статусов с учётом роли, второй — по подстроке
        через ``OR``.

        Публично видны только опубликованные статьи; модераторы и
        администраторы видят также черновики и могут фильтровать по статусу.
        '''
        if not is_privileged_user(user):
            article_status = ArticleStatus.published

        filters: list[ColumnElement[bool]] = []
        if article_status is not None:
            filters.append(Article.status == article_status)

        filters.extend(
            getattr(Article, name) == value
            for name, value in compare_filters.items()
            if value is not None
        )

        if search:
            # Поиск нечувствителен к регистру: ``lower()`` корректно
            # работает и с кириллицей. Значение подставляется как
            # параметр, что защищает от SQL-инъекций.
            needle = search.lower()
            filters.append(
                or_(
                    func.lower(Article.title).contains(needle),
                    func.lower(Article.content).contains(needle),
                )
            )

        try:
            items, total, pages = await self._articles.list_articles(
                page, size, filters=filters,
            )

        except SQLAlchemyError as exc:
            raise db_error(exc) from exc

        result = serialize_articles(items)

        return Page(
            items=result, total=total, page=page, size=size, pages=pages
        )

    async def create_article(
        self,
        user: User,
        data: ArticleCreate,
    ) -> ArticleRead:
        '''Создаёт статью авторизованным пользователем.

        Тональность и возрастное ограничение вычисляются сервисом модерации
        автоматически — клиент не может подделать эти значения.
        '''
        # Категория загружается до вставки: её идентификатор идёт в
        # статью, а отсутствующая категория отвечает 404 с внятным
        # текстом.
        try:
            category = await self.get_or_404(
                Category, data.category_id, 'Категория не найдена'
            )

        except SQLAlchemyError as exc:
            raise db_error(exc) from exc

        article_data = await NewArticle.from_model(
            data, category, user, self._moderation
        )

        try:
            article = await self._articles.add(Article(**asdict(article_data)))

        except SQLAlchemyError as exc:
            raise db_error(exc) from exc

        return serialize_article(article)

    async def read_article(
        self,
        user: User | None,
        article_id: int,
    ) -> ArticleRead:
        '''Возвращает статью по идентификатору.

        Черновик доступен только автору, модератору и администратору; для
        остальных возвращается 404, чтобы не раскрывать факт существования
        черновика.
        '''
        try:
            article = await self._get_article_or_404(article_id)

        except SQLAlchemyError as exc:
            raise db_error(exc) from exc

        if article.status == ArticleStatus.draft:
            if user is None or (
                user.id != article.author_id
                and not is_privileged_user(user)
            ):
                raise NotFoundError('Статья не найдена')

        return serialize_article(article)

    async def update_article(
        self,
        user: User,
        article_id: int,
        data: ArticleUpdate,
    ) -> ArticleRead:
        '''Обновляет статью автором или администратором.

        Если изменился контент, тональность и возрастное ограничение
        пересчитываются заново.
        '''
        try:
            article = await self._get_article_or_404(article_id)

        except SQLAlchemyError as exc:
            raise db_error(exc) from exc

        if user.id != article.author_id and not is_admin(user):
            raise PermissionDeniedError('Недостаточно прав')

        # ``exclude_unset`` даёт только реально переданные поля: их
        # отсутствие означает «не менять», а ``None`` в теле запроса —
        # ошибка валидации, до сервиса такой запрос не доходит.
        updates = data.model_dump(exclude_unset=True)

        category_id = updates.pop('category_id', None)
        if category_id is not None:
            try:
                updates['category'] = await self.get_or_404(
                    Category, category_id, 'Категория не найдена'
                )

            except SQLAlchemyError as exc:
                raise db_error(exc) from exc

        content = updates.get('content')

        # Модерация вызывается только при смене текста: для неизменного
        # содержания ранее вычисленные значения остаются актуальными.
        if content is not None and content != article.content:
            result = await self._moderation.analyze(content)
            updates['sentiment'] = result.sentiment
            updates['age_rating'] = result.age_rating

        try:
            article = await self._articles.update(article, **updates)

        except SQLAlchemyError as exc:
            raise db_error(exc) from exc

        return serialize_article(article)

    async def delete_article(
        self, user: User, article_id: int
    ) -> None:
        '''Удаляет статью автором или администратором.

        Связанные комментарии и лайки удаляются каскадно.
        '''
        try:
            article = await self.get_or_404(
                Article, article_id, 'Статья не найдена'
            )

        except SQLAlchemyError as exc:
            raise db_error(exc) from exc

        if user.id != article.author_id and not is_admin(user):
            raise PermissionDeniedError('Недостаточно прав')

        try:
            await self._articles.delete(article)

        except SQLAlchemyError as exc:
            raise db_error(exc) from exc

    async def article_statistics(
        self, article_id: int
    ) -> ArticleStatistics:
        '''Статистика статьи: количество лайков и комментариев.

        Оба счётчика и проверка существования статьи выполняются одним
        запросом репозитория: отсутствие строки означает 404, а нули —
        реально пустую статистику.
        '''
        try:
            counters = await self._articles.count_for(article_id)

        except SQLAlchemyError as exc:
            raise db_error(exc) from exc

        if counters is None:
            raise NotFoundError('Статья не найдена')

        likes_count, comments_count = counters

        return ArticleStatistics(
            article_id=article_id,
            likes_count=likes_count,
            comments_count=comments_count,
        )
