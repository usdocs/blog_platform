'''Вспомогательные функции для создания тестовых данных.

Вынесены в отдельный модуль (а не в conftest), чтобы тесты импортировали их
явно и оставались читаемыми. Функции работают напрямую с БД через сессии,
минуя HTTP, — так тесты короче и не зависят от порядка вызова эндпоинтов.
'''

from typing import cast

from app.core.enums import ArticleStatus, CommentStatus, Sentiment, UserRole
from app.core.security import hash_password
from app.db.session import async_session_factory
from app.models.article import Article
from app.models.category import Category
from app.models.comment import Comment
from app.models.like import Like
from app.models.user import User

# Пароль по умолчанию для тестовых пользователей
DEFAULT_PASSWORD = 'Passw0rd!'


async def create_user(
    username: str = 'alice',
    password: str = DEFAULT_PASSWORD,
    role: UserRole = UserRole.user,
    first_name: str = 'Алиса',
    last_name: str = 'Иванова',
) -> int:
    '''Создаёт пользователя в БД и возвращает его идентификатор.'''
    async with async_session_factory() as session:
        user = User(
            username=username,
            first_name=first_name,
            last_name=last_name,
            password_hash=hash_password(password),
            role=role,
        )
        session.add(user)
        await session.commit()
        await session.refresh(user)
        return cast(int, user.id)


async def create_category(name: str = 'Технологии') -> int:
    '''Создаёт категорию в БД и возвращает её идентификатор.'''
    async with async_session_factory() as session:
        category = Category(name=name)
        session.add(category)
        await session.commit()
        await session.refresh(category)
        return cast(int, category.id)


async def create_article(
    author_id: int,
    category_id: int,
    title: str = 'Статья',
    content: str = 'Текст статьи',
    status: ArticleStatus = ArticleStatus.published,
    sentiment: Sentiment = Sentiment.neutral,
    age_rating: int = 0,
) -> int:
    '''Создаёт статью в БД и возвращает её идентификатор.'''
    async with async_session_factory() as session:
        article = Article(
            title=title,
            content=content,
            category_id=category_id,
            author_id=author_id,
            status=status,
            sentiment=sentiment,
            age_rating=age_rating,
        )
        session.add(article)
        await session.commit()
        await session.refresh(article)
        return cast(int, article.id)


async def create_comment(
    article_id: int,
    author_id: int,
    text_value: str = 'Комментарий',
    status: CommentStatus = CommentStatus.approved,
) -> int:
    '''Создаёт комментарий в БД и возвращает его идентификатор.'''
    async with async_session_factory() as session:
        comment = Comment(
            text=text_value,
            article_id=article_id,
            author_id=author_id,
            status=status,
        )
        session.add(comment)
        await session.commit()
        await session.refresh(comment)
        return cast(int, comment.id)


async def create_like(article_id: int, user_id: int) -> int:
    '''Создаёт лайк в БД и возвращает его идентификатор.'''
    async with async_session_factory() as session:
        like = Like(article_id=article_id, user_id=user_id)
        session.add(like)
        await session.commit()
        await session.refresh(like)
        return cast(int, like.id)


async def login(client, username: str, password: str) -> dict[str, str]:
    '''Аутентифицирует пользователя и возвращает пару токенов.'''
    response = await client.post(
        '/api/v1/auth/login',
        json={'username': username, 'password': password},
    )
    assert response.status_code == 200, response.text
    return cast(dict[str, str], response.json())


async def auth_headers(client, username: str, password: str) -> dict[str, str]:
    '''Возвращает заголовок авторизации для пользователя.

    Использует access-токен, полученный через эндпоинт входа.
    '''
    tokens = await login(client, username, password)
    return {'Authorization': f'Bearer {tokens["access_token"]}'}
