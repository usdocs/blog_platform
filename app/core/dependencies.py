'''Зависимости FastAPI: доступ к БД, аутентификация, авторизация,
фабрики репозиториев и сервисов.

Репозитории и сервисы — классы, которые внедряются в эндпоинты через
``Depends``. Каждая фабрика создаёт объект с сессией БД (и нужными
репозиториями либо сервисом модерации) на время обработки запроса.
'''

from typing import Annotated, cast

from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.enums import UserRole
from app.core.security import decode_token
from app.db.session import get_db
from app.models.user import User
from app.repositories.articles import ArticleRepository
from app.repositories.categories import CategoryRepository
from app.repositories.comments import CommentRepository
from app.repositories.likes import LikeRepository
from app.repositories.users import UserRepository
from app.services.articles import ArticleService
from app.services.auth import AuthService
from app.services.categories import CategoryService
from app.services.comments import CommentService
from app.services.likes import LikeService
from app.services.moderation import ModerationService, get_moderation_service
from app.services.users import UserService

# Схема аутентификации Bearer. auto_error=False — чтобы вернуть собственный
# текст ошибки, а не стандартный.
_bearer_scheme = HTTPBearer(auto_error=False)

# Типизированная зависимость для сессии БД
DbSession = Annotated[AsyncSession, Depends(get_db)]


async def get_current_user(
    credentials: Annotated[
        HTTPAuthorizationCredentials | None, Depends(_bearer_scheme)
    ],
    db: DbSession,
) -> User:
    '''Возвращает текущего пользователя по access-токену.'''
    if credentials is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail='Не авторизован: отсутствует токен',
        )

    payload = decode_token(credentials.credentials, 'access')

    try:
        user_id = int(cast(str, payload['sub']))

    except (KeyError, ValueError) as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail='Недействительный токен',
        ) from exc

    user = cast(User | None, await db.get(User, user_id))

    if user is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail='Пользователь не найден',
        )

    return user


# Зависимость «текущий авторизованный пользователь»
CurrentUser = Annotated[User, Depends(get_current_user)]


async def get_optional_user(
    credentials: Annotated[
        HTTPAuthorizationCredentials | None, Depends(_bearer_scheme)
    ],
    db: DbSession,
) -> User | None:
    '''Возвращает пользователя, если передан валидный токен, иначе None.

    Используется в эндпоинтах, доступных и без авторизации (например,
    публичный список статей), где автор/роль лишь расширяют видимость.
    '''
    if credentials is None:
        return None

    try:
        payload = decode_token(credentials.credentials, 'access')
        user_id = int(cast(str, payload['sub']))

    except (HTTPException, KeyError, ValueError):
        return None

    return cast(User | None, await db.get(User, user_id))


OptionalUser = Annotated[User | None, Depends(get_optional_user)]


async def get_current_admin(user: CurrentUser) -> User:
    '''Проверяет, что текущий пользователь — администратор.'''
    if user.role != UserRole.admin:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail='Недостаточно прав: требуется роль администратора',
        )

    return user


AdminUser = Annotated[User, Depends(get_current_admin)]


async def get_current_moderator(user: CurrentUser) -> User:
    '''Проверяет, что пользователь — модератор или администратор.'''
    if user.role not in (UserRole.moderator, UserRole.admin):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail='Недостаточно прав: требуется роль модератора',
        )

    return user


ModeratorUser = Annotated[User, Depends(get_current_moderator)]


# --- Зависимость сервиса модерации ---
ModerationDep = Annotated[ModerationService, Depends(get_moderation_service)]


# --- Фабрики репозиториев ---

def get_user_repository(db: DbSession) -> UserRepository:
    '''Создаёт репозиторий пользователей с текущей сессией.'''
    return UserRepository(db)


def get_article_repository(db: DbSession) -> ArticleRepository:
    '''Создаёт репозиторий статей с текущей сессией.'''
    return ArticleRepository(db)


def get_category_repository(db: DbSession) -> CategoryRepository:
    '''Создаёт репозиторий категорий с текущей сессией.'''
    return CategoryRepository(db)


def get_comment_repository(db: DbSession) -> CommentRepository:
    '''Создаёт репозиторий комментариев с текущей сессией.'''
    return CommentRepository(db)


def get_like_repository(db: DbSession) -> LikeRepository:
    '''Создаёт репозиторий лайков с текущей сессией.'''
    return LikeRepository(db)


# Типизированные зависимости репозиториев
UserRepositoryDep = Annotated[
    UserRepository, Depends(get_user_repository)
]

ArticleRepositoryDep = Annotated[
    ArticleRepository, Depends(get_article_repository)
]
CategoryRepositoryDep = Annotated[
    CategoryRepository, Depends(get_category_repository)
]
CommentRepositoryDep = Annotated[
    CommentRepository, Depends(get_comment_repository)
]
LikeRepositoryDep = Annotated[
    LikeRepository, Depends(get_like_repository)
]


# --- Фабрики сервисов ---

def get_auth_service(
    db: DbSession,
    users: UserRepositoryDep,
) -> AuthService:
    '''Собирает сервис аутентификации из сессии и репозитория.'''
    return AuthService(db, users)


def get_user_service(
    db: DbSession,
    users: UserRepositoryDep,
    articles: ArticleRepositoryDep,
) -> UserService:
    '''Собирает сервис пользователей из сессии и репозиториев.'''
    return UserService(db, users, articles)


def get_category_service(
    db: DbSession,
    categories: CategoryRepositoryDep,
) -> CategoryService:
    '''Собирает сервис категорий из сессии и репозитория.'''
    return CategoryService(db, categories)


def get_article_service(
    db: DbSession,
    articles: ArticleRepositoryDep,
    moderation: ModerationDep,
) -> ArticleService:
    '''Собирает сервис статей из сессии, репозитория и модерации.'''
    return ArticleService(db, articles, moderation)


def get_comment_service(
    db: DbSession,
    comments: CommentRepositoryDep,
) -> CommentService:
    '''Собирает сервис комментариев из сессии и репозитория.'''
    return CommentService(db, comments)


def get_like_service(
    db: DbSession,
    likes: LikeRepositoryDep,
) -> LikeService:
    '''Собирает сервис лайков из сессии и репозитория.'''
    return LikeService(db, likes)


# Типизированные зависимости сервисов
AuthServiceDep = Annotated[AuthService, Depends(get_auth_service)]

UserServiceDep = Annotated[UserService, Depends(get_user_service)]
CategoryServiceDep = Annotated[CategoryService, Depends(get_category_service)]
ArticleServiceDep = Annotated[ArticleService, Depends(get_article_service)]
CommentServiceDep = Annotated[CommentService, Depends(get_comment_service)]
LikeServiceDep = Annotated[LikeService, Depends(get_like_service)]
