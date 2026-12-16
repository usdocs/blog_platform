'''Тесты эндпоинтов категорий (CRUD).'''

from app.core.enums import UserRole
from tests.helpers import (
    DEFAULT_PASSWORD,
    auth_headers,
    create_article,
    create_category,
    create_user,
)

PREFIX = '/api/v1/categories'


async def test_list_categories_empty(client):
    '''Пустой список категорий.'''
    response = await client.get(PREFIX)
    assert response.status_code == 200
    assert response.json()['total'] == 0
    assert response.json()['items'] == []


async def test_list_categories_with_search(client):
    '''Поиск категорий по названию (без учёта регистра).'''
    await create_category('Технологии')
    await create_category('Наука')
    response = await client.get(PREFIX, params={'search': 'тех'})
    assert response.status_code == 200
    data = response.json()
    assert data['total'] == 1
    assert data['items'][0]['name'] == 'Технологии'


async def test_create_category_as_admin(client):
    '''Администратор может создать категорию.'''
    await create_user('admin', role=UserRole.admin)
    headers = await auth_headers(client, 'admin', DEFAULT_PASSWORD)
    response = await client.post(
        PREFIX, json={'name': 'Наука'}, headers=headers
    )
    assert response.status_code == 201
    data = response.json()
    assert data['name'] == 'Наука'
    # 201 Created содержит Location с URI созданной категории
    assert response.headers['location'] == (
        f'/api/v1/categories/{data["id"]}'
    )


async def test_create_category_as_user_forbidden(client):
    '''Обычный пользователь не может создать категорию.'''
    await create_user('alice')
    headers = await auth_headers(client, 'alice', DEFAULT_PASSWORD)
    response = await client.post(
        PREFIX, json={'name': 'Наука'}, headers=headers
    )
    assert response.status_code == 403


async def test_create_category_duplicate(client):
    '''Создание категории с дублирующимся названием — 409.'''
    await create_user('admin', role=UserRole.admin)
    await create_category('Наука')
    headers = await auth_headers(client, 'admin', DEFAULT_PASSWORD)
    response = await client.post(
        PREFIX, json={'name': 'Наука'}, headers=headers
    )
    assert response.status_code == 409


async def test_create_category_without_auth(client):
    '''Создание категории без токена — 401.'''
    response = await client.post(PREFIX, json={'name': 'Наука'})
    assert response.status_code == 401


async def test_read_category(client):
    '''Получение категории по идентификатору.'''
    category_id = await create_category('Наука')
    response = await client.get(f'{PREFIX}/{category_id}')
    assert response.status_code == 200
    assert response.json()['name'] == 'Наука'


async def test_read_category_not_found(client):
    '''Несуществующая категория — 404.'''
    response = await client.get(f'{PREFIX}/9999')
    assert response.status_code == 404


async def test_update_category_all_null_422(client):
    '''PATCH категории с null в name — 422: обновлять нечего.'''
    category_id = await create_category()
    await create_user('admin', role=UserRole.admin)
    headers = await auth_headers(client, 'admin', DEFAULT_PASSWORD)

    response = await client.patch(
        f'{PREFIX}/{category_id}', json={'name': None}, headers=headers
    )
    assert response.status_code == 422


async def test_update_category_as_admin(client):
    '''Администратор может переименовать категорию.'''
    await create_user('admin', role=UserRole.admin)
    category_id = await create_category('Наука')
    headers = await auth_headers(client, 'admin', DEFAULT_PASSWORD)
    response = await client.patch(
        f'{PREFIX}/{category_id}',
        json={'name': 'Естествознание'},
        headers=headers,
    )
    assert response.status_code == 200
    assert response.json()['name'] == 'Естествознание'


async def test_delete_empty_category(client):
    '''Пустую категорию можно удалить.'''
    await create_user('admin', role=UserRole.admin)
    category_id = await create_category()
    headers = await auth_headers(client, 'admin', DEFAULT_PASSWORD)
    response = await client.delete(f'{PREFIX}/{category_id}', headers=headers)
    assert response.status_code == 204


async def test_delete_category_conflict(client):
    '''Категорию со статьями удалить нельзя: RESTRICT -> 409.'''
    await create_user('admin', role=UserRole.admin)
    user_id = await create_user('alice')
    category_id = await create_category()
    await create_article(user_id, category_id)

    headers = await auth_headers(client, 'admin', DEFAULT_PASSWORD)
    response = await client.delete(f'{PREFIX}/{category_id}', headers=headers)
    assert response.status_code == 409


async def test_delete_category_as_user_forbidden(client):
    '''Обычный пользователь не может удалить категорию.'''
    await create_user('alice')
    category_id = await create_category()
    headers = await auth_headers(client, 'alice', DEFAULT_PASSWORD)
    response = await client.delete(f'{PREFIX}/{category_id}', headers=headers)
    assert response.status_code == 403
