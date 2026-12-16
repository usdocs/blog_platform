'''Тесты зависимостей аутентификации и авторизации.

Проверяют краевые случаи ``get_current_user`` и ``get_optional_user``:
некорректный идентификатор в токене, удалённый пользователь и невалидный
токен на публичном эндпоинте.
'''

from datetime import timedelta

from app.core.security import _create_token, create_access_token

PREFIX = '/api/v1'


async def test_current_user_invalid_sub(client):
    '''Access-токен с некорректным идентификатором отклоняется (401).'''
    token = _create_token('bad-sub', 'access', timedelta(minutes=5))
    headers = {'Authorization': f'Bearer {token}'}
    response = await client.get(f'{PREFIX}/users/me', headers=headers)
    assert response.status_code == 401


async def test_current_user_not_found(client):
    '''Access-токен несуществующего пользователя — 401.'''
    token = create_access_token(999999)
    headers = {'Authorization': f'Bearer {token}'}
    response = await client.get(f'{PREFIX}/users/me', headers=headers)
    assert response.status_code == 401


async def test_optional_user_invalid_token_returns_public(client):
    '''Невалидный токен на публичном эндпоинте не блокирует доступ.'''
    headers = {'Authorization': 'Bearer garbage'}
    response = await client.get(f'{PREFIX}/articles', headers=headers)
    assert response.status_code == 200
