'''Тесты эндпоинтов лайков статей.'''

from tests.helpers import (
    DEFAULT_PASSWORD,
    auth_headers,
    create_article,
    create_category,
    create_user,
)

PREFIX = '/api/v1/articles'


async def _article():
    '''Создаёт автора, лайкера и статью.'''
    author_id = await create_user('author')
    liker_id = await create_user('liker')
    category_id = await create_category()
    article_id = await create_article(author_id, category_id)
    return article_id, liker_id


async def test_like_article(client):
    '''Первый лайк — 201.'''
    article_id, liker_id = await _article()
    headers = await auth_headers(client, 'liker', DEFAULT_PASSWORD)

    response = await client.post(
        f'{PREFIX}/{article_id}/like', headers=headers
    )
    assert response.status_code == 201
    data = response.json()
    assert data['article_id'] == article_id
    assert data['user_id'] == liker_id
    # 201 Created содержит Location с URI созданного лайка
    assert response.headers['location'] == (
        f'/api/v1/articles/{article_id}/likes/{data["id"]}'
    )


async def test_like_article_idempotent(client):
    '''Повторный лайк возвращает существующий (200, без дубля).'''
    article_id, _ = await _article()
    headers = await auth_headers(client, 'liker', DEFAULT_PASSWORD)

    first = await client.post(f'{PREFIX}/{article_id}/like', headers=headers)
    second = await client.post(f'{PREFIX}/{article_id}/like', headers=headers)
    assert first.status_code == 201
    assert second.status_code == 200
    # Один и тот же лайк
    assert first.json()['id'] == second.json()['id']


async def test_like_requires_auth(client):
    '''Лайк без токена — 401.'''
    article_id, _ = await _article()
    response = await client.post(f'{PREFIX}/{article_id}/like')
    assert response.status_code == 401


async def test_like_unknown_article(client):
    '''Лайк несуществующей статьи — 404.'''
    await create_user('liker')
    headers = await auth_headers(client, 'liker', DEFAULT_PASSWORD)
    response = await client.post(f'{PREFIX}/9999/like', headers=headers)
    assert response.status_code == 404


async def test_unlike_article(client):
    '''Снятие лайка — 204.'''
    article_id, _ = await _article()
    headers = await auth_headers(client, 'liker', DEFAULT_PASSWORD)
    await client.post(f'{PREFIX}/{article_id}/like', headers=headers)

    response = await client.delete(
        f'{PREFIX}/{article_id}/like', headers=headers
    )
    assert response.status_code == 204


async def test_unlike_without_like(client):
    '''Снятие отсутствующего лайка — 204 (идемпотентно).'''
    article_id, _ = await _article()
    headers = await auth_headers(client, 'liker', DEFAULT_PASSWORD)
    response = await client.delete(
        f'{PREFIX}/{article_id}/like', headers=headers
    )
    assert response.status_code == 204


async def test_list_likes(client):
    '''Список лайков статьи с пагинацией.'''
    article_id, _ = await _article()
    headers = await auth_headers(client, 'liker', DEFAULT_PASSWORD)
    await client.post(f'{PREFIX}/{article_id}/like', headers=headers)

    response = await client.get(f'{PREFIX}/{article_id}/likes')
    assert response.status_code == 200
    data = response.json()
    assert data['total'] == 1
    assert data['items'][0]['user_id'] is not None
