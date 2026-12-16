'''Юнит-тесты бизнес-правил сервисов (без БД и без HTTP).

Тесты нижнего уровня пирамиды: сервис собирается с фейковыми
репозиториями (``fakes.FakeRepo``) и проверяет только свои правила —
права доступа, видимость по статусам, фильтрацию, модерацию. Ошибки БД
покрыты отдельным файлом ``test_service_db_errors.py``.
'''

import pytest
from pydantic import ValidationError
from sqlalchemy import ColumnElement

from app.core.enums import ArticleStatus, CommentStatus, UserRole
from app.core.exceptions import (
    ConflictError,
    NotFoundError,
    PermissionDeniedError,
)
from app.schemas.article import ArticleCreate, ArticleUpdate
from app.schemas.auth import ChangePasswordRequest
from app.schemas.category import CategoryCreate, CategoryUpdate
from app.schemas.comment import (
    CommentCreate,
    CommentModerate,
    CommentUpdate,
)
from app.schemas.user import UserCreate
from app.services.articles import ArticleService
from app.services.categories import CategoryService
from app.services.comments import CommentService
from app.services.likes import LikeService
from app.services.users import UserService
from tests.unit.fakes import (
    FakeModeration,
    FakeRepo,
    make_article,
    make_category,
    make_comment,
    make_like,
    make_user,
)

ADMIN = make_user(1, 'admin', UserRole.admin)
AUTHOR = make_user(2, 'author', UserRole.user)
MODERATOR = make_user(3, 'mod', UserRole.moderator)


def _ok(value):
    '''Возвращает асинхронную функцию, отдающую ``value``.'''
    async def _method(*args, **kwargs):
        return value

    return _method


def _stub_object(service, obj):
    '''Подменяет базовый репозиторий: объект найден.'''

    repo = FakeRepo()
    repo.set('get_by_id', _ok(obj))
    repo.set('exists_by_id', _ok(obj is not None))
    service._repository = repo


def _stub_missing(service):
    '''Подменяет базовый репозиторий: объект не найден (ветка 404).'''
    repo = FakeRepo()
    repo.set('get_by_id', _ok(None))
    repo.set('exists_by_id', _ok(False))
    service._repository = repo


def _statuses_of(filters, table='articles', enum=ArticleStatus):
    '''Достаёт статус из ``=``-выражения по колонке ``status`` в фильтрах.'''
    for element in filters:
        if isinstance(element, ColumnElement):
            clause = str(
                element.compile(compile_kwargs={'literal_binds': True})
            )
            if clause.startswith(f'{table}.status'):
                return [
                    status.value
                    for status in enum
                    if status.value in clause
                ]

    return None


def _page(repo, name, items, total=1, pages=1):
    '''Настраивает метод ``name`` фейка на выдачу страницы ``items``.'''
    async def _list(*args, **kwargs):
        return items, total, pages

    repo.set(name, _list)


# --- Статьи ---

@pytest.fixture
def article_service():
    '''ArticleService с фейками статей и модерации.'''
    articles = FakeRepo()
    articles.set('get_with_relations', _ok(None))
    return ArticleService(None, articles, FakeModeration())


async def test_list_articles_anonymous_only_published(article_service):
    '''Анониму список фильтруется только опубликованными статусами.'''
    _page(article_service._articles, 'list_articles', [make_article()])
    page = await article_service.list_articles(None, 1, 20)
    _args, kwargs = article_service._articles.call_args('list_articles')
    assert _statuses_of(kwargs['filters']) == [ArticleStatus.published]
    assert page.total == 1
    assert page.items[0].title == 'Заголовок'


async def test_list_articles_admin_status_filter(article_service):
    '''Администратор может фильтровать по статусу (в т.ч. черновики).'''
    _page(article_service._articles, 'list_articles', [], 0)
    await article_service.list_articles(
        ADMIN, 1, 20, article_status=ArticleStatus.draft
    )
    _args, kwargs = article_service._articles.call_args('list_articles')
    assert _statuses_of(kwargs['filters']) == [ArticleStatus.draft]


async def test_list_articles_privileged_sees_all(article_service):
    '''Привилегированный пользователь без фильтра видит все статусы.'''
    _page(article_service._articles, 'list_articles', [], 0)
    await article_service.list_articles(MODERATOR, 1, 20)
    _args, kwargs = article_service._articles.call_args('list_articles')
    assert _statuses_of(kwargs['filters']) is None


async def test_read_article_draft_forbidden_for_anonymous(
    article_service
):
    '''Черновик недоступен анониму — 404.'''
    article_service._articles.set(
        'get_with_relations',
        _ok(make_article(status=ArticleStatus.draft)),
    )
    with pytest.raises(NotFoundError):
        await article_service.read_article(None, 100)


async def test_read_article_author_sees_draft(article_service):
    '''Автор видит собственный черновик.'''
    article_service._articles.set(
        'get_with_relations',
        _ok(
            make_article(
                status=ArticleStatus.draft, author_id=AUTHOR.id
            )
        ),
    )
    result = await article_service.read_article(AUTHOR, 100)
    assert result.status == ArticleStatus.draft


async def test_read_article_missing_raises_404(article_service):
    '''Несуществующая статья — ``NotFoundError``.'''
    with pytest.raises(NotFoundError):
        await article_service.read_article(None, 100)


async def test_create_article_uses_moderation(article_service):
    '''При создании тон и рейтинг берутся из модерации, не от клиента.'''
    _stub_object(article_service, make_category())
    article_service._articles.set(
        'add', _ok(make_article(status=ArticleStatus.draft))
    )
    data = ArticleCreate(
        title='T', content='c', category_id=10,
        status=ArticleStatus.draft,
    )
    result = await article_service.create_article(AUTHOR, data)
    (article,), _kwargs = article_service._articles.call_args('add')
    assert article.sentiment is not None
    assert article.age_rating is not None
    assert result.status == ArticleStatus.draft


async def test_update_article_foreign_403(article_service):
    '''Чужую статью без роли администратора редактировать нельзя — 403.'''
    article_service._articles.set(
        'get_with_relations', _ok(make_article(author_id=AUTHOR.id))
    )
    with pytest.raises(PermissionDeniedError):
        await article_service.update_article(
            MODERATOR, 100, ArticleUpdate(title='x')
        )


async def test_update_article_same_content_keeps_sentiment(
    article_service
):
    '''Контент не менялся — модерация не вызывается, тон сохраняется.'''
    article = make_article(author_id=AUTHOR.id)
    article_service._articles.set('get_with_relations', _ok(article))
    article_service._articles.set('update', _ok(article))
    await article_service.update_article(
        AUTHOR, 100, ArticleUpdate(title='Новый заголовок')
    )
    _args, kwargs = article_service._articles.call_args('update')
    assert 'sentiment' not in kwargs
    assert 'age_rating' not in kwargs


async def test_delete_article_not_author_403(article_service):
    '''Удаление чужой статьи обычным пользователем — 403.'''
    _stub_object(article_service, make_article(author_id=AUTHOR.id))
    with pytest.raises(PermissionDeniedError):
        await article_service.delete_article(MODERATOR, 100)


async def test_delete_article_author_ok(article_service):
    '''Автор удаляет свою статью.'''
    article = make_article(author_id=AUTHOR.id)
    _stub_object(article_service, article)
    article_service._articles.set('delete', _ok(None))
    await article_service.delete_article(AUTHOR, 100)
    assert article_service._articles.count('delete') == 1


async def test_article_statistics_counts(article_service):
    '''Статистика отдаёт счётчики из одного запроса репозитория.'''
    article_service._articles.set('count_for', _ok((3, 7)))
    stats = await article_service.article_statistics(100)
    assert stats.likes_count == 3
    assert stats.comments_count == 7


async def test_article_statistics_missing_404(article_service):
    '''Статистика несуществующей статьи — 404.'''
    article_service._articles.set('count_for', _ok(None))
    with pytest.raises(NotFoundError):
        await article_service.article_statistics(100)


# --- Комментарии ---

@pytest.fixture
def comment_service():
    '''CommentService поверх фейкового репозитория комментариев.'''
    comments = FakeRepo()
    comments.set('get_with_author', _ok(None))
    return CommentService(None, comments)


async def test_create_comment_status_pending(comment_service):
    '''Новый комментарий всегда создаётся как ``pending``.'''
    _stub_object(comment_service, make_article())
    comment_service._comments.set(
        'create', _ok(make_comment(status=CommentStatus.pending))
    )
    result = await comment_service.create_comment(
        100, AUTHOR, CommentCreate(text='Привет')
    )
    _args, kwargs = comment_service._comments.call_args('create')
    assert kwargs['status'] == CommentStatus.pending
    assert result.status == CommentStatus.pending


async def test_list_comments_anonymous_only_approved(comment_service):
    '''Анониму видны только одобренные комментарии.'''
    _stub_object(comment_service, make_article())
    _page(comment_service._comments, 'list_comments', [make_comment()])
    await comment_service.list_comments(100, None, 1, 20)
    _args, kwargs = comment_service._comments.call_args('list_comments')
    assert _statuses_of(
        kwargs['filters'], 'comments', CommentStatus
    ) == [CommentStatus.approved]


async def test_list_comments_moderator_status_filter(comment_service):
    '''Модератор фильтрует по конкретному статусу модерации.'''
    _stub_object(comment_service, make_article())
    _page(comment_service._comments, 'list_comments', [], 0)
    await comment_service.list_comments(
        100, MODERATOR, 1, 20,
        comment_status=CommentStatus.pending,
    )
    _args, kwargs = comment_service._comments.call_args('list_comments')
    assert _statuses_of(
        kwargs['filters'], 'comments', CommentStatus
    ) == [CommentStatus.pending]


async def test_list_comments_missing_article_404(comment_service):
    '''Список комментариев несуществующей статьи — 404.'''
    _stub_missing(comment_service)
    with pytest.raises(NotFoundError):
        await comment_service.list_comments(100, None, 1, 20)


async def test_read_comment_pending_not_author_404(comment_service):
    '''Неодобренный комментарий обычному другому читателю — 404.'''
    comment_service._comments.set(
        'get_with_author',
        _ok(
            make_comment(
                author_id=AUTHOR.id,
                status=CommentStatus.pending,
            )
        ),
    )
    other = make_user(7, 'other', UserRole.user)
    with pytest.raises(NotFoundError):
        await comment_service.read_comment(200, other)


async def test_read_comment_pending_anonymous_404(comment_service):
    '''Неодобренный комментарий анониму не показывается — 404.'''
    comment_service._comments.set(
        'get_with_author',
        _ok(
            make_comment(
                author_id=AUTHOR.id,
                status=CommentStatus.pending,
            )
        ),
    )
    with pytest.raises(NotFoundError):
        await comment_service.read_comment(200, None)


async def test_read_comment_pending_author_ok(comment_service):
    '''Автор видит собственный неодобренный комментарий.'''
    comment_service._comments.set(
        'get_with_author',
        _ok(
            make_comment(
                author_id=AUTHOR.id,
                status=CommentStatus.pending,
            )
        ),
    )
    result = await comment_service.read_comment(200, AUTHOR)
    assert result.status == CommentStatus.pending


async def test_update_comment_not_author_403(comment_service):
    '''Чужий комментарий редактировать нельзя — 403.'''
    comment_service._comments.set(
        'get_with_author', _ok(make_comment(author_id=AUTHOR.id))
    )
    other = make_user(7, 'other', UserRole.user)
    with pytest.raises(PermissionDeniedError):
        await comment_service.update_comment(
            200, other, CommentUpdate(text='x')
        )


async def test_update_comment_author_ok(comment_service):
    '''Автор редактирует свой комментарий.'''
    comment = make_comment(author_id=AUTHOR.id)
    comment_service._comments.set('get_with_author', _ok(comment))
    comment_service._comments.set('update', _ok(comment))
    result = await comment_service.update_comment(
        200, AUTHOR, CommentUpdate(text='Обновлён')
    )
    assert result.id == comment.id


async def test_delete_comment_moderator_ok(comment_service):
    '''Модератор удаляет чужой комментарий.'''
    comment_service._comments.set(
        'get_with_author', _ok(make_comment(author_id=AUTHOR.id))
    )
    comment_service._comments.set('delete', _ok(None))
    await comment_service.delete_comment(200, MODERATOR)
    assert comment_service._comments.count('delete') == 1


async def test_moderate_comment_sets_status(comment_service):
    '''Модерация переводит комментарий в указанный статус.'''
    comment_service._comments.set('get_with_author', _ok(make_comment()))
    comment_service._comments.set(
        'update', _ok(make_comment(status=CommentStatus.rejected))
    )
    result = await comment_service.moderate_comment(
        200, CommentModerate(status=CommentStatus.rejected)
    )
    _args, kwargs = comment_service._comments.call_args('update')
    assert kwargs['status'] == CommentStatus.rejected
    assert result.status == CommentStatus.rejected


def test_update_empty_body_rejected_by_schema():
    '''Пустое тело PATCH отвергается схемой (422).'''
    for schema in (ArticleUpdate, CategoryUpdate, CommentUpdate):
        with pytest.raises(ValidationError):
            schema()


def test_password_all_problems_in_one_message():
    '''Слабый пароль: все нарушения в одном сообщении (422).'''
    with pytest.raises(ValidationError) as excinfo:
        UserCreate(username='bob', first_name='Б', last_name='К',
                   password='password')

    message = excinfo.value.errors()[0]['msg']
    assert 'заглавная' in message
    assert 'спецсимвол' in message

    with pytest.raises(ValidationError) as excinfo:
        ChangePasswordRequest(old_password='x', new_password='P@ss 0rd')
    assert 'пробелы' in excinfo.value.errors()[0]['msg']

    with pytest.raises(ValidationError) as excinfo:
        ChangePasswordRequest(old_password='x', new_password='Password1')
    assert 'спецсимвол' in excinfo.value.errors()[0]['msg']

    with pytest.raises(ValidationError) as excinfo:
        ChangePasswordRequest(old_password='x', new_password='P@sSwWoRd')
    assert 'цифра' in excinfo.value.errors()[0]['msg']

    # Валидные пароли проходят обе схемы.
    UserCreate(username='bob', first_name='Б', last_name='К',
               password='P@ssw0rd')
    ChangePasswordRequest(old_password='x', new_password='Пароль1!')


def test_update_all_null_rejected_by_schema():
    '''Явный null во всех полях PATCH отвергается схемой (422).'''
    for schema, body in (
        (ArticleUpdate, {'title': None, 'content': None}),
        (CategoryUpdate, {'name': None}),
        (CommentUpdate, {'text': None}),
    ):
        with pytest.raises(ValidationError):
            schema(**body)


# --- Категории ---

@pytest.fixture
def category_service():
    '''CategoryService поверх фейкового репозитория категорий.'''
    categories = FakeRepo()
    categories.set('name_exists', _ok(False))
    return CategoryService(None, categories)


async def test_list_categories_search_filter(category_service):
    '''Поиск добавляет фильтр по названию к одному запросу списка.'''
    _page(category_service._categories, 'list_categories', [make_category()])
    result = await category_service.list_categories(1, 20, 'Катег')
    _args, kwargs = category_service._categories.call_args('list_categories')
    assert len(kwargs['filters']) == 1
    assert result.items[0].name == 'Категория'


async def test_create_category_duplicate_conflict(category_service):
    '''Повторное название категории — конфликт 409.'''
    category_service._categories.set('name_exists', _ok(True))
    with pytest.raises(ConflictError):
        await category_service.create_category(CategoryCreate(name='X'))


async def test_create_category_ok(category_service):
    '''Новая категория создаётся и возвращается схемой.'''
    category_service._categories.set(
        'create', _ok(make_category(10, 'X'))
    )
    result = await category_service.create_category(
        CategoryCreate(name='X')
    )
    assert result.name == 'X'


async def test_delete_category_removes(category_service):
    '''Категория удаляется одним вызовом репозитория.'''
    _stub_object(category_service, make_category())
    category_service._categories.set('delete', _ok(None))
    await category_service.delete_category(10)
    assert category_service._categories.count('delete') == 1


async def test_delete_category_missing_404(category_service):
    '''Удаление несуществующей категории - 404.'''
    _stub_missing(category_service)
    with pytest.raises(NotFoundError):
        await category_service.delete_category(10)
    assert category_service._categories.count('delete') == 0


async def test_update_category_renames(category_service):
    '''Обновление меняет название.'''
    _stub_object(category_service, make_category())
    category_service._categories.set(
        'update', _ok(make_category(10, 'Новое'))
    )
    result = await category_service.update_category(
        10, CategoryUpdate(name='Новое')
    )
    assert result.name == 'Новое'


# --- Пользователи ---

@pytest.fixture
def user_service():
    '''UserService поверх фейковых репозиториев пользователей/статей.'''
    users = FakeRepo()
    articles = FakeRepo()
    articles.set('count_by_author', _ok(4))
    _page(articles, 'list_articles', [make_article()])
    return UserService(None, users, articles)


async def test_read_me_includes_articles_count(user_service):
    '''В личном кабинете считается число статей пользователя.'''
    result = await user_service.read_me(AUTHOR)
    assert result.id == AUTHOR.id
    assert result.articles_count == 4


async def test_read_my_articles_filter_by_author(user_service):
    '''Свои статьи фильтруются по автору.'''
    page = await user_service.read_my_articles(AUTHOR, 1, 20)
    assert page.total == 1
    _args, kwargs = user_service._articles.call_args('list_articles')
    assert str(kwargs['filters'][0]).startswith('articles.author_id')


# --- Лайки ---

@pytest.fixture
def like_service():
    '''LikeService поверх фейкового репозитория лайков.'''
    return LikeService(None, FakeRepo())


async def test_like_new_returns_created_flag(like_service):
    '''Первый лайк возвращается с флагом «создан сейчас».'''
    _stub_object(like_service, make_article())
    like_service._likes.set('get', _ok(None))
    like_service._likes.set('create', _ok(make_like()))
    result, created = await like_service.like_article(100, AUTHOR)
    assert created is True
    assert result.id == 300


async def test_like_existing_idempotent(like_service):
    '''Повторный лайк возвращает существующий без создания нового.'''
    _stub_object(like_service, make_article())
    like_service._likes.set('get', _ok(make_like()))
    _result, created = await like_service.like_article(100, AUTHOR)
    assert created is False
    assert like_service._likes.count('create') == 0


async def test_unlike_found_deletes(like_service):
    '''Снятие существующего лайка удаляет запись.'''
    _stub_object(like_service, make_article())
    like_service._likes.set('get', _ok(make_like()))
    like_service._likes.set('delete', _ok(None))
    await like_service.unlike_article(100, AUTHOR)
    assert like_service._likes.count('delete') == 1


async def test_unlike_missing_article_404(like_service):
    '''Снятие лайка с несуществующей статьи — 404.'''
    _stub_missing(like_service)
    with pytest.raises(NotFoundError):
        await like_service.unlike_article(100, AUTHOR)


async def test_unlike_absent_noop(like_service):
    '''Снятие несуществующего лайка не выполняет удалений.'''
    _stub_object(like_service, make_article())
    like_service._likes.set('get', _ok(None))
    await like_service.unlike_article(100, AUTHOR)
    assert like_service._likes.count('delete') == 0


async def test_list_likes_page(like_service):
    '''Список лайков статьи собирается в страницу.'''
    _stub_object(like_service, make_article())
    _page(like_service._likes, 'list_likes', [make_like()])
    result = await like_service.list_likes(100, 1, 20)
    assert result.total == 1
    assert result.items[0].article_id == 100


async def test_list_likes_missing_article_404(like_service):
    '''Список лайков несуществующей статьи — 404.'''
    _stub_missing(like_service)
    with pytest.raises(NotFoundError):
        await like_service.list_likes(100, 1, 20)
