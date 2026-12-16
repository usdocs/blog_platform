'''Тесты слоя представления: эндпоинты формируют HTTP-ответ.

Каждый эндпоинт ловит доменное исключение сервиса в ``except
DomainError`` и превращает его в ``HTTPException`` (``to_http_exception``).
Здесь зависимости подменяются так, чтобы сервис бросал доменное
исключение, — и проверяется, что эндпоинт отдаёт правильный HTTP-статус.
'''

import pytest

from app.core.dependencies import (
    get_article_service,
    get_category_service,
    get_comment_service,
    get_current_admin,
    get_current_moderator,
    get_current_user,
    get_like_service,
    get_user_service,
)
from app.core.exceptions import (
    ConflictError,
    NotFoundError,
    PermissionDeniedError,
)
from app.main import app

USER_ID = 99


class _Raising:
    '''Заглушка сервиса: любой метод бросает переданное исключение.'''

    def __init__(self, exc: Exception) -> None:
        '''Сохраняет исключение, которое будет брошено при обращении.'''
        self._exc = exc

    def __getattr__(self, name):
        '''Возвращает функцию, вызов которой бросает доменное исключение.'''
        async def _fail(*args, **kwargs):
            raise self._exc

        return _fail


def _raise_for(exc: Exception):
    '''Возвращает зависимость, отдающую сервис, бросающий исключение.'''
    return lambda: _Raising(exc)


@pytest.fixture(autouse=True)
def _clear_overrides():
    '''Сбрасывает переопределения зависимостей после каждого теста.'''
    yield
    app.dependency_overrides.clear()


@pytest.fixture(
    params=[
        (NotFoundError('не найдено'), 404),
        (ConflictError('конфликт'), 409),
        (PermissionDeniedError('запрещено'), 403),
    ],
    ids=['404', '409', '403'],
)
def exc_status(request):
    '''Пары «доменное исключение → HTTP-статус» для слоя представления.'''
    return request.param


@pytest.fixture
def as_user():
    '''Подменяет текущего пользователя фиктивным идентификатором.'''
    async def _user():
        return USER_ID

    app.dependency_overrides[get_current_user] = _user


@pytest.fixture
def as_admin():
    '''Подменяет текущего пользователя фиктивным администратором.'''
    async def _admin():
        return USER_ID

    app.dependency_overrides[get_current_admin] = _admin


@pytest.fixture
def as_moderator():
    '''Подменяет текущего пользователя фиктивным модератором.'''
    async def _moderator():
        return USER_ID

    app.dependency_overrides[get_current_moderator] = _moderator


async def test_users_me_maps_domain_error(client, as_user, exc_status):
    '''Личный кабинет отдаёт статус доменной ошибки сервиса.'''
    exc, status = exc_status
    app.dependency_overrides[get_user_service] = _raise_for(exc)
    response = await client.get('/api/v1/users/me')
    assert response.status_code == status


async def test_users_articles_maps_domain_error(client, as_user, exc_status):
    '''Список своих статей отдаёт статус доменной ошибки сервиса.'''
    exc, status = exc_status
    app.dependency_overrides[get_user_service] = _raise_for(exc)
    response = await client.get('/api/v1/users/me/articles')
    assert response.status_code == status


async def test_categories_list_maps_domain_error(client, exc_status):
    '''Список категорий отдаёт статус доменной ошибки.'''
    exc, status = exc_status
    app.dependency_overrides[get_category_service] = _raise_for(exc)
    response = await client.get('/api/v1/categories')
    assert response.status_code == status


async def test_categories_by_id_maps_domain_error(client, exc_status):
    '''Категория по идентификатору отдаёт статус доменной ошибки.'''
    exc, status = exc_status
    app.dependency_overrides[get_category_service] = _raise_for(exc)
    response = await client.get('/api/v1/categories/1')
    assert response.status_code == status


async def test_articles_list_maps_domain_error(client, exc_status):
    '''Список статей отдаёт статус доменной ошибки.'''
    exc, status = exc_status
    app.dependency_overrides[get_article_service] = _raise_for(exc)
    response = await client.get('/api/v1/articles')
    assert response.status_code == status


async def test_articles_by_id_maps_domain_error(client, exc_status):
    '''Статья по идентификатору отдаёт статус доменной ошибки.'''
    exc, status = exc_status
    app.dependency_overrides[get_article_service] = _raise_for(exc)
    response = await client.get('/api/v1/articles/1')
    assert response.status_code == status


async def test_articles_stats_maps_domain_error(client, exc_status):
    '''Статистика статьи отдаёт статус доменной ошибки.'''
    exc, status = exc_status
    app.dependency_overrides[get_article_service] = _raise_for(exc)
    response = await client.get('/api/v1/articles/1/statistics')
    assert response.status_code == status


async def test_comments_list_maps_domain_error(client, exc_status):
    '''Список комментариев отдаёт статус доменной ошибки.'''
    exc, status = exc_status
    app.dependency_overrides[get_comment_service] = _raise_for(exc)
    response = await client.get('/api/v1/articles/1/comments')
    assert response.status_code == status


async def test_comment_by_id_maps_domain_error(client, exc_status):
    '''Комментарий по идентификатору отдаёт статус доменной ошибки.'''
    exc, status = exc_status
    app.dependency_overrides[get_comment_service] = _raise_for(exc)
    response = await client.get('/api/v1/comments/1')
    assert response.status_code == status


async def test_likes_list_maps_domain_error(client, exc_status):
    '''Список лайков отдаёт статус доменной ошибки.'''
    exc, status = exc_status
    app.dependency_overrides[get_like_service] = _raise_for(exc)
    response = await client.get('/api/v1/articles/1/likes')
    assert response.status_code == status


async def test_category_create_maps_domain_error(client, as_admin, exc_status):
    '''Создание категории отдаёт статус доменной ошибки.'''
    exc, status = exc_status
    app.dependency_overrides[get_category_service] = _raise_for(exc)
    response = await client.post('/api/v1/categories', json={'name': 'X'})
    assert response.status_code == status


async def test_category_update_maps_domain_error(client, as_admin, exc_status):
    '''Обновление категории отдаёт статус доменной ошибки.'''
    exc, status = exc_status
    app.dependency_overrides[get_category_service] = _raise_for(exc)
    response = await client.patch('/api/v1/categories/1', json={'name': 'X'})
    assert response.status_code == status


async def test_category_delete_maps_domain_error(client, as_admin, exc_status):
    '''Удаление категории отдаёт статус доменной ошибки.'''
    exc, status = exc_status
    app.dependency_overrides[get_category_service] = _raise_for(exc)
    response = await client.delete('/api/v1/categories/1')
    assert response.status_code == status


async def test_comment_create_maps_domain_error(client, as_user, exc_status):
    '''Добавление комментария отдаёт статус доменной ошибки.'''
    exc, status = exc_status
    app.dependency_overrides[get_comment_service] = _raise_for(exc)
    response = await client.post(
        '/api/v1/articles/1/comments', json={'text': 'hello'}
    )
    assert response.status_code == status


async def test_comment_moderate_maps_domain_error(
    client, as_moderator, exc_status
):
    '''Модерация комментария отдаёт статус доменной ошибки.'''
    exc, status = exc_status
    app.dependency_overrides[get_comment_service] = _raise_for(exc)
    response = await client.patch(
        '/api/v1/comments/1/moderate', json={'status': 'approved'}
    )
    assert response.status_code == status


async def test_like_article_maps_domain_error(client, as_user, exc_status):
    '''Постановка лайка отдаёт статус доменной ошибки.'''
    exc, status = exc_status
    app.dependency_overrides[get_like_service] = _raise_for(exc)
    response = await client.post('/api/v1/articles/1/like')
    assert response.status_code == status


async def test_unlike_article_maps_domain_error(client, as_user, exc_status):
    '''Снятие лайка отдаёт статус доменной ошибки.'''
    exc, status = exc_status
    app.dependency_overrides[get_like_service] = _raise_for(exc)
    response = await client.delete('/api/v1/articles/1/like')
    assert response.status_code == status
