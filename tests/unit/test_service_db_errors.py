'''Проверка проброса ошибок БД сервисным слоем.

Репозиторий логирует и пробрасывает ``SQLAlchemyError``; сервис ловит
его в ``except`` и через ``raise db_error(exc) from exc`` переводит
исключение. Здесь каждый публичный метод сервиса вызывается поверх
репозитория, который бросает ошибку БД, - так покрываются блоки
``except SQLAlchemyError`` бизнес-логики.
'''

from datetime import datetime
from types import SimpleNamespace

import pytest
from sqlalchemy.exc import SQLAlchemyError

from app.core.enums import ArticleStatus, CommentStatus, Sentiment, UserRole
from app.core.exceptions import ConflictError, DatabaseError
from app.models.category import Category
from app.schemas.article import ArticleCreate, ArticleUpdate
from app.schemas.auth import (
    ChangePasswordRequest,
    LoginRequest,
    RefreshRequest,
)
from app.schemas.category import CategoryCreate, CategoryUpdate
from app.schemas.comment import (
    CommentCreate,
    CommentModerate,
    CommentUpdate,
)
from app.schemas.user import UserCreate
from app.services.articles import ArticleService
from app.services.auth import AuthService
from app.services.categories import CategoryService
from app.services.comments import CommentService
from app.services.likes import LikeService
from app.services.users import UserService

DB_ERROR = 'database is unavailable'


class _Boom:
    '''Заглушка: любое обращение к атрибуту возвращает бросатель ошибки.'''

    def __getattr__(self, name):
        '''Возвращает функцию, вызов которой бросает ошибку БД.'''
        async def _fail(*args, **kwargs):
            '''Имитирует сбой обращения к базе данных.'''
            raise SQLAlchemyError(DB_ERROR)

        return _fail


class _BoomAfter(_Boom):
    '''Бросает ошибку БД только после первого (успешного) обращения.'''

    def __init__(self) -> None:
        '''Сбрасывает счётчик обращений.'''
        self.calls = 0

    def __getattr__(self, name):
        '''Первый вызов возвращает ``None``, второй бросает ошибку БД.'''
        async def _fail(*args, **kwargs):
            '''Пропускает первый запрос, далее имитирует сбой БД.'''
            self.calls += 1
            if self.calls == 1:
                return None

            raise SQLAlchemyError(DB_ERROR)

        return _fail


class _Admin:
    '''Фиктивный администратор для проверки прав без обращения к БД.'''

    id = 1
    role = UserRole.admin


USER = _Admin()


def _svc(service):
    '''Подменяет внутренний базовый репозиторий сервиса на бросатель.'''
    service._repository = _Boom()
    return service


async def _get_or_404_ok(model, obj_id, detail='Объект не найден'):
    '''Заглушка get_or_404: объект с идентификатором, без обращения к БД.'''
    return SimpleNamespace(id=obj_id)


def _patch_get_or_404_ok(service):
    '''Подменяет get_or_404, чтобы пройти проверку 404 до сбоя БД.'''
    service.get_or_404 = _get_or_404_ok


def _patch_exists_ok(service):
    '''Подменяет exists, чтобы пройти проверку существования до сбоя БД.'''

    async def _exists_ok(model, obj_id):
        '''Существование объекта подтверждено без обращения к БД.'''
        return True

    service.exists = _exists_ok


@pytest.fixture
def auth_service():
    '''AuthService поверх репозитория, бросающего ошибку БД.'''
    return _svc(AuthService(None, _Boom()))


@pytest.fixture
def user_service():
    '''UserService поверх репозиториев, бросающих ошибку БД.'''
    return _svc(UserService(None, _Boom(), _Boom()))


@pytest.fixture
def category_service():
    '''CategoryService поверх репозитория, бросающего ошибку БД.'''
    return _svc(CategoryService(None, _Boom()))


@pytest.fixture
def article_service():
    '''ArticleService поверх репозиториев, бросающих ошибку БД.'''
    return _svc(ArticleService(None, _Boom(), _Boom()))


@pytest.fixture
def comment_service():
    '''CommentService поверх репозитория, бросающего ошибку БД.'''
    return _svc(CommentService(None, _Boom()))


@pytest.fixture
def like_service():
    '''LikeService поверх репозитория, бросающего ошибку БД.'''
    return _svc(LikeService(None, _Boom()))


async def test_auth_register_db_error(auth_service):
    '''Ошибка БД при регистрации переводится в DatabaseError.'''
    data = UserCreate(
        username='alice',
        password='Passw0rd!',
        first_name='A',
        last_name='B',
    )
    with pytest.raises(DatabaseError):
        await auth_service.register(data)


async def test_auth_login_db_error(auth_service):
    '''Ошибка БД при входе переводится в DatabaseError.'''
    with pytest.raises(DatabaseError):
        await auth_service.login(LoginRequest(username='a', password='b'))


async def test_auth_refresh_second_block_db_error(auth_service):
    '''Ошибка БД при поиске пользователя при обновлении токена.'''
    from app.core.security import create_refresh_token

    async def _fail(*args, **kwargs):
        raise SQLAlchemyError(DB_ERROR)

    auth_service._users.get_by_id = _fail
    with pytest.raises(DatabaseError):
        await auth_service.refresh(
            RefreshRequest(refresh_token=create_refresh_token(1))
        )


async def test_auth_register_second_block_db_error(auth_service):
    '''Ошибка БД при вставке пользователя (после проверки уникальности).'''

    async def _none(username):
        return None

    auth_service._users.get_by_username = _none
    data = UserCreate(
        username='alice',
        password='Passw0rd!',
        first_name='A',
        last_name='B',
    )
    with pytest.raises(DatabaseError):
        await auth_service.register(data)


async def test_auth_refresh_bad_token(auth_service):
    '''Невалидный refresh-токен даёт AuthenticationError без обращения к БД.'''
    from app.core.exceptions import AuthenticationError

    with pytest.raises(AuthenticationError):
        await auth_service.refresh(RefreshRequest(refresh_token='bad'))


async def test_auth_change_password_wrong_old(auth_service):
    '''Неверный текущий пароль даёт BadRequestError без обращения к БД.'''
    from app.core.exceptions import BadRequestError
    from app.core.security import hash_password

    class _Hashed:
        id = 1
        password_hash = hash_password('Passw0rd!')

    with pytest.raises(BadRequestError):
        await auth_service.change_password(
            _Hashed(),
            ChangePasswordRequest(
                old_password='wrong-password', new_password='Passw0rd!'
            ),
        )


async def test_auth_change_password_db_error(auth_service):
    '''Ошибка БД при смене пароля переводится в DatabaseError.'''
    from app.core.security import hash_password

    class _Real:
        id = 1
        password_hash = hash_password('Passw0rd!')

    req = ChangePasswordRequest(
        old_password='Passw0rd!', new_password='New-P@ssw0rd'
    )
    with pytest.raises(DatabaseError):
        await auth_service.change_password(_Real(), req)


async def test_user_read_me_db_error(user_service):
    '''Ошибка БД при чтении профиля переводится в DatabaseError.'''
    with pytest.raises(DatabaseError):
        await user_service.read_me(USER)


async def test_user_read_my_articles_db_error(user_service):
    '''Ошибка БД при чтении статей пользователя - DatabaseError.'''
    with pytest.raises(DatabaseError):
        await user_service.read_my_articles(USER, 1, 20)


def _user_row(user_id=1):
    '''Фиктивный ORM-пользователь для проверки обновления/удаления.'''
    from datetime import datetime as dt

    from app.models.user import User

    return User(
        id=user_id,
        username='admin',
        first_name='A',
        last_name='B',
        role=UserRole.admin,
        password_hash='x',
        created_at=dt(2026, 1, 1),
    )


def _stub_user_repo(service):
    '''get_or_404 отдаёт админа; update/delete бросают ошибку БД.'''

    async def _get(model, user_id, detail=''):
        return _user_row(user_id)

    async def _fail(*args, **kwargs):
        raise SQLAlchemyError(DB_ERROR)

    service.get_or_404 = _get
    service._users.update = _fail
    service._users.delete = _fail


async def test_category_list_db_error(category_service):
    '''Ошибка БД при списке категорий - DatabaseError.'''
    with pytest.raises(DatabaseError):
        await category_service.list_categories(1, 20)


async def test_category_create_db_error(category_service):
    '''Ошибка БД при создании категории - DatabaseError.'''
    with pytest.raises(DatabaseError):
        await category_service.create_category(CategoryCreate(name='X'))


async def test_category_read_db_error(category_service):
    '''Ошибка БД при чтении категории - DatabaseError.'''
    with pytest.raises(DatabaseError):
        await category_service.read_category(1)


async def test_category_create_existing_db_error(category_service):
    '''Существующая категория переводится в ConflictError.'''

    async def _existing(name):
        return True

    category_service._categories.name_exists = _existing
    with pytest.raises(ConflictError):
        await category_service.create_category(CategoryCreate(name='X'))


async def test_category_create_second_block_db_error(category_service):
    '''Ошибка БД при вставке категории (после проверки уникальности).'''

    async def _none(name):
        return False

    category_service._categories.name_exists = _none
    with pytest.raises(DatabaseError):
        await category_service.create_category(CategoryCreate(name='X'))


async def test_category_update_second_block_db_error(category_service):
    '''Ошибка БД при обновлении категории (после получения объекта).'''
    _patch_get_or_404_ok(category_service)
    with pytest.raises(DatabaseError):
        await category_service.update_category(
            1, CategoryUpdate(name='X')
        )


async def test_category_update_db_error(category_service):
    '''Ошибка БД при обновлении категории - DatabaseError.'''
    with pytest.raises(DatabaseError):
        await category_service.update_category(
            1, CategoryUpdate(name='X')
        )


async def test_category_delete_db_error(category_service):
    '''Ошибка БД при удалении категории - DatabaseError.'''
    with pytest.raises(DatabaseError):
        await category_service.delete_category(1)


async def test_article_list_db_error(article_service):
    '''Ошибка БД при списке статей переводится в DatabaseError.'''
    with pytest.raises(DatabaseError):
        await article_service.list_articles(None, 1, 20)


async def test_article_list_privileged_db_error(article_service):
    '''Ошибка БД в привилегированной ветке - DatabaseError.'''
    with pytest.raises(DatabaseError):
        await article_service.list_articles(
            USER, 1, 20, article_status=ArticleStatus.published
        )


async def test_article_create_db_error(article_service):
    '''Ошибка БД при создании статьи - DatabaseError.'''
    data = ArticleCreate(
        title='T', content='c', category_id=1,
        status=ArticleStatus.draft,
    )
    with pytest.raises(DatabaseError):
        await article_service.create_article(USER, data)


async def test_article_read_db_error(article_service):
    '''Ошибка БД при чтении статьи переводится в DatabaseError.'''
    with pytest.raises(DatabaseError):
        await article_service.read_article(None, 1)


async def test_article_update_db_error(article_service):
    '''Ошибка БД при обновлении статьи - DatabaseError.'''
    with pytest.raises(DatabaseError):
        await article_service.update_article(
            USER, 1, ArticleUpdate(title='x')
        )


async def test_article_update_category_db_error(article_service):
    '''Ошибка БД при проверке категории во время обновления статьи.'''

    async def _get_rel(article_id):
        return _article_row()

    article_service._articles.get_with_relations = _get_rel
    with pytest.raises(DatabaseError):
        await article_service.update_article(
            USER, 1, ArticleUpdate(category_id=5)
        )


async def test_article_delete_db_error(article_service):
    '''Ошибка БД при удалении статьи - DatabaseError.'''
    with pytest.raises(DatabaseError):
        await article_service.delete_article(USER, 1)


async def test_article_statistics_db_error(article_service):
    '''Ошибка БД в статистике статьи - DatabaseError.'''
    with pytest.raises(DatabaseError):
        await article_service.article_statistics(1)


def _stub_article_repo(service, row):
    '''get_or_404 и get_with_relations отдают row; update/delete - сбой.'''
    _patch_get_or_404_ok(service)

    async def _get_rel(article_id):
        return row

    async def _fail_update(*args, **kwargs):
        raise SQLAlchemyError(DB_ERROR)

    async def _fail_delete(*args, **kwargs):
        raise SQLAlchemyError(DB_ERROR)

    service._articles.get_with_relations = _get_rel
    service._articles.update = _fail_update
    service._articles.delete = _fail_delete


async def test_article_update_second_block_db_error(article_service):
    '''Ошибка БД во втором блоке обновления (после проверки прав).'''
    _stub_article_repo(article_service, _article_row())
    _stub_moderation(article_service)
    with pytest.raises(DatabaseError):
        await article_service.update_article(
            USER, 1, ArticleUpdate(content='new content')
        )


async def test_article_delete_second_block_db_error(article_service):
    '''Ошибка БД во втором блоке удаления (после проверки прав).'''
    row = _article_row()

    async def _get_article(model, article_id, detail=''):
        return row

    article_service.get_or_404 = _get_article

    async def _fail_delete(*args, **kwargs):
        raise SQLAlchemyError(DB_ERROR)

    article_service._articles.delete = _fail_delete
    with pytest.raises(DatabaseError):
        await article_service.delete_article(USER, 1)


def _stub_comment_repo(service, row):
    '''get_with_author отдаёт row; update/delete - сразу сбой БД.'''

    async def _get_auth(comment_id):
        return row

    async def _fail(*args, **kwargs):
        raise SQLAlchemyError(DB_ERROR)

    service._comments.get_with_author = _get_auth
    service._comments.update = _fail
    service._comments.delete = _fail


def _comment_row():
    '''Фиктивный ORM-комментарий со всеми полями для сериализации.'''
    row = type('C', (), {})()
    row.id = 1
    row.text = 'hi'
    row.article_id = 1
    row.author_id = 1
    row.status = CommentStatus.approved
    row.created_at = datetime(2026, 1, 1)
    row.author = type('U', (), {'username': 'u'})()
    return row


async def test_comment_list_second_block_db_error(comment_service):
    '''Ошибка БД при выборке списка комментариев (после 404-проверки).'''
    _patch_exists_ok(comment_service)
    with pytest.raises(DatabaseError):
        await comment_service.list_comments(1, USER, 1, 20)


async def test_comment_create_second_block_db_error(comment_service):
    '''Ошибка БД при вставке комментария (после 404-проверки).'''
    _patch_exists_ok(comment_service)
    with pytest.raises(DatabaseError):
        await comment_service.create_comment(
            1, USER, CommentCreate(text='hi')
        )


async def test_comment_update_second_block_db_error(comment_service):
    '''Ошибка БД при обновлении комментария (после проверки прав).'''
    _stub_comment_repo(comment_service, _comment_row())
    with pytest.raises(DatabaseError):
        await comment_service.update_comment(
            1, USER, CommentUpdate(text='hi')
        )


async def test_comment_delete_second_block_db_error(comment_service):
    '''Ошибка БД при удалении комментария (после проверки прав).'''
    _stub_comment_repo(comment_service, _comment_row())
    with pytest.raises(DatabaseError):
        await comment_service.delete_comment(1, USER)


async def test_comment_moderate_second_block_db_error(comment_service):
    '''Ошибка БД при модерации комментария (после получения).'''
    _stub_comment_repo(comment_service, _comment_row())
    data = CommentModerate(status=CommentStatus.approved)
    with pytest.raises(DatabaseError):
        await comment_service.moderate_comment(1, data)


def _stub_moderation(service):
    '''Подменяет модерацию фиктивным результатом без внешнего вызова.'''
    from app.services.moderation import ModerationResult

    async def _analyze(text):
        return ModerationResult(sentiment=Sentiment.neutral, age_rating=0)

    service._moderation.analyze = _analyze


def _ok_then_fail(first_result):
    '''Первый вызов отдаёт ``first_result``, второй бросает ошибку БД.'''
    state = {'n': 0}

    async def _call(*args, **kwargs):
        state['n'] += 1
        if state['n'] == 1:
            return first_result

        raise SQLAlchemyError(DB_ERROR)

    return _call


def _article_row():
    '''Фиктивная ORM-строка статьи со всеми полями для сериализации.'''
    row = type('A', (), {})()
    row.id = 1
    row.title = 'T'
    row.content = 'c'
    row.status = ArticleStatus.draft
    row.sentiment = Sentiment.neutral
    row.age_rating = 0
    row.category_id = 1
    row.author_id = 1
    row.created_at = datetime(2026, 1, 1)
    row.updated_at = datetime(2026, 1, 1)
    row.category = Category(id=1, name='X')
    row.author = type('U', (), {'username': 'u'})()
    return row


async def test_article_read_draft_forbidden(article_service):
    '''Черновик недоступен анониму: 404 без обращения к БД (403-ветка).'''
    row = _article_row()

    async def _get_rel(article_id):
        return row

    article_service._articles.get_with_relations = _get_rel
    from app.core.exceptions import NotFoundError

    with pytest.raises(NotFoundError):
        await article_service.read_article(None, 1)


async def test_article_create_after_get_db_error(article_service):
    '''Ошибка БД при создании статьи (после проверки категории).'''
    _patch_get_or_404_ok(article_service)
    _stub_moderation(article_service)
    data = ArticleCreate(
        title='T', content='c', category_id=1,
        status=ArticleStatus.draft,
    )
    with pytest.raises(DatabaseError):
        await article_service.create_article(USER, data)


async def test_comment_list_db_error(comment_service):
    '''Ошибка БД при списке комментариев - DatabaseError.'''
    with pytest.raises(DatabaseError):
        await comment_service.list_comments(1, USER, 1, 20)


async def test_comment_list_privileged_db_error(comment_service):
    '''Ошибка БД в привилегированной ветке - DatabaseError.'''
    with pytest.raises(DatabaseError):
        await comment_service.list_comments(
            1, USER, 1, 20, CommentStatus.approved
        )


async def test_comment_create_db_error(comment_service):
    '''Ошибка БД при создании комментария - DatabaseError.'''
    with pytest.raises(DatabaseError):
        await comment_service.create_comment(
            1, USER, CommentCreate(text='hi')
        )


async def test_comment_read_db_error(comment_service):
    '''Ошибка БД при чтении комментария - DatabaseError.'''
    with pytest.raises(DatabaseError):
        await comment_service.read_comment(1, None)


async def test_comment_update_db_error(comment_service):
    '''Ошибка БД при обновлении комментария - DatabaseError.'''
    with pytest.raises(DatabaseError):
        await comment_service.update_comment(
            1, USER, CommentUpdate(text='hi')
        )


async def test_comment_delete_db_error(comment_service):
    '''Ошибка БД при удалении комментария - DatabaseError.'''
    with pytest.raises(DatabaseError):
        await comment_service.delete_comment(1, USER)


async def test_comment_moderate_db_error(comment_service):
    '''Ошибка БД при модерации комментария - DatabaseError.'''
    data = CommentModerate(status=CommentStatus.approved)
    with pytest.raises(DatabaseError):
        await comment_service.moderate_comment(1, data)


async def test_like_article_db_error(like_service):
    '''Ошибка БД при лайке статьи переводится в DatabaseError.'''
    with pytest.raises(DatabaseError):
        await like_service.like_article(1, USER)


async def test_like_get_db_error(like_service):
    '''Ошибка БД при проверке существующего лайка - DatabaseError.'''
    _patch_exists_ok(like_service)
    with pytest.raises(DatabaseError):
        await like_service.like_article(1, USER)


async def test_unlike_get_db_error(like_service):
    '''Ошибка БД при поиске лайка при снятии - DatabaseError.'''
    _patch_exists_ok(like_service)
    with pytest.raises(DatabaseError):
        await like_service.unlike_article(1, USER)


async def test_unlike_article_db_error(like_service):
    '''Ошибка БД при снятии лайка переводится в DatabaseError.'''
    with pytest.raises(DatabaseError):
        await like_service.unlike_article(1, USER)


async def test_list_likes_db_error(like_service):
    '''Ошибка БД при списке лайков переводится в DatabaseError.'''
    with pytest.raises(DatabaseError):
        await like_service.list_likes(1, 1, 20)


async def test_like_article_existing_db_error(like_service):
    '''Повторный лайк возвращает существующий без второго запроса.'''
    from datetime import datetime as dt

    from app.models.like import Like

    _patch_exists_ok(like_service)

    async def _get(article_id, user_id):
        return Like(
            id=1, article_id=1, user_id=1, created_at=dt(2026, 1, 1)
        )

    like_service._likes.get = _get
    result, created = await like_service.like_article(1, USER)
    assert created is False


async def test_like_article_new_db_error(like_service):
    '''Ошибка БД при вставке нового лайка - DatabaseError.'''
    _patch_exists_ok(like_service)

    async def _none(article_id, user_id):
        return None

    like_service._likes.get = _none
    with pytest.raises(DatabaseError):
        await like_service.like_article(1, USER)


async def test_unlike_found_db_error(like_service):
    '''Ошибка БД при удалении найденного лайка - DatabaseError.'''
    from datetime import datetime as dt

    from app.models.like import Like

    _patch_exists_ok(like_service)

    async def _get(article_id, user_id):
        return Like(article_id=1, user_id=1, created_at=dt(2026, 1, 1))

    async def _fail(like):
        raise SQLAlchemyError(DB_ERROR)

    like_service._likes.get = _get
    like_service._likes.delete = _fail
    with pytest.raises(DatabaseError):
        await like_service.unlike_article(1, USER)


async def test_unlike_not_found_ok(like_service):
    '''Снятие несуществующего лайка завершается успешно без ошибки.'''
    _patch_exists_ok(like_service)

    async def _none(article_id, user_id):
        return None

    like_service._likes.get = _none
    await like_service.unlike_article(1, USER)


async def test_list_likes_second_block_db_error(like_service):
    '''Ошибка БД при выборке лайков (после 404-проверки статьи).'''
    _patch_exists_ok(like_service)
    with pytest.raises(DatabaseError):
        await like_service.list_likes(1, 1, 20)
