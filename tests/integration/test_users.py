'''Тесты эндпоинтов пользователей и личного кабинета.'''

from app.core.enums import ArticleStatus
from tests.helpers import (
    DEFAULT_PASSWORD,
    auth_headers,
    create_article,
    create_category,
    create_user,
)

PREFIX = '/api/v1/users'


async def test_read_me_requires_auth(client):
    '''Личный кабинет без токена — 401.'''
    response = await client.get(f'{PREFIX}/me')
    assert response.status_code == 401


async def test_read_me(client):
    '''Личный кабинет возвращает профиль и счётчик статей.'''
    user_id = await create_user('alice')
    category_id = await create_category()
    await create_article(user_id, category_id)
    await create_article(user_id, category_id, title='Вторая')

    headers = await auth_headers(client, 'alice', DEFAULT_PASSWORD)
    response = await client.get(f'{PREFIX}/me', headers=headers)
    assert response.status_code == 200
    data = response.json()
    assert data['username'] == 'alice'
    assert data['articles_count'] == 2
    assert 'password_hash' not in data


async def test_read_my_articles_includes_drafts(client):
    '''Список своих статей включает черновики.'''
    user_id = await create_user('alice')
    category_id = await create_category()
    await create_article(user_id, category_id, status=ArticleStatus.draft)
    await create_article(user_id, category_id, title='Публичная')

    headers = await auth_headers(client, 'alice', DEFAULT_PASSWORD)
    response = await client.get(f'{PREFIX}/me/articles', headers=headers)
    assert response.status_code == 200
    data = response.json()
    assert data['total'] == 2
    assert len(data['items']) == 2
