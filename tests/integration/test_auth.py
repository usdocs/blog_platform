'''Тесты эндпоинтов аутентификации.'''

from datetime import timedelta

from app.core.security import _create_token, create_refresh_token
from tests.helpers import DEFAULT_PASSWORD, create_user, login

PREFIX = '/api/v1/auth'


async def test_register_success(client):
    '''Успешная регистрация возвращает 201 и профиль без пароля.'''
    response = await client.post(
        f'{PREFIX}/register',
        json={
            'username': 'alice',
            'password': DEFAULT_PASSWORD,
            'first_name': 'Алиса',
            'last_name': 'Иванова',
        },
    )
    assert response.status_code == 201, response.text
    data = response.json()
    assert data['username'] == 'alice'
    assert data['role'] == 'user'
    # 201 Created содержит Location с URI созданного профиля
    assert response.headers['location'] == f'/api/v1/users/{data["id"]}'
    # Пароль (и его хеш) не должны попадать в ответ
    assert 'password' not in data
    assert 'password_hash' not in data


async def test_register_duplicate_username(client):
    '''Повторная регистрация с тем же логином — 409.'''
    await create_user('alice')
    response = await client.post(
        f'{PREFIX}/register',
        json={
            'username': 'alice',
            'password': DEFAULT_PASSWORD,
            'first_name': 'Алиса',
            'last_name': 'Иванова',
        },
    )
    assert response.status_code == 409


async def test_register_short_password(client):
    '''Слишком короткий пароль отклоняется валидацией (422).'''
    response = await client.post(
        f'{PREFIX}/register',
        json={
            'username': 'bob',
            'password': 'short',
            'first_name': 'Боб',
            'last_name': 'Петров',
        },
    )
    assert response.status_code == 422


async def test_register_weak_password(client):
    '''Пароль без заглавной/спецсимвола отклоняется (422).'''
    for weak in ['password1', 'Password1', 'PASSWORD1!', '12345678']:
        response = await client.post(
            f'{PREFIX}/register',
            json={
                'username': 'bob',
                'password': weak,
                'first_name': 'Боб',
                'last_name': 'Петров',
            },
        )
        assert response.status_code == 422, weak


async def test_register_empty_username(client):
    '''Пустой логин (из пробелов) отклоняется валидацией.'''
    response = await client.post(
        f'{PREFIX}/register',
        json={
            'username': '   ',
            'password': DEFAULT_PASSWORD,
            'first_name': 'Боб',
            'last_name': 'Петров',
        },
    )
    assert response.status_code == 422


async def test_login_success(client):
    '''Успешный вход возвращает пару токенов.'''
    await create_user('alice')
    data = await login(client, 'alice', DEFAULT_PASSWORD)
    assert 'access_token' in data
    assert 'refresh_token' in data
    assert data['token_type'] == 'bearer'


async def test_login_wrong_password(client):
    '''Неверный пароль — 401.'''
    await create_user('alice')
    response = await client.post(
        f'{PREFIX}/login',
        json={'username': 'alice', 'password': 'wrong-password'},
    )
    assert response.status_code == 401


async def test_login_unknown_user(client):
    '''Несуществующий пользователь — 401.'''
    response = await client.post(
        f'{PREFIX}/login',
        json={'username': 'nobody', 'password': DEFAULT_PASSWORD},
    )
    assert response.status_code == 401


async def test_refresh_success(client):
    '''Refresh-токен выдаёт новую пару токенов.'''
    await create_user('alice')
    tokens = await login(client, 'alice', DEFAULT_PASSWORD)
    response = await client.post(
        f'{PREFIX}/refresh', json={'refresh_token': tokens['refresh_token']}
    )
    assert response.status_code == 200
    data = response.json()
    assert 'access_token' in data
    assert 'refresh_token' in data


async def test_refresh_with_access_token_fails(client):
    '''Access-токен нельзя использовать для обновления (неверный тип).'''
    await create_user('alice')
    tokens = await login(client, 'alice', DEFAULT_PASSWORD)
    response = await client.post(
        f'{PREFIX}/refresh', json={'refresh_token': tokens['access_token']}
    )
    assert response.status_code == 401


async def test_refresh_invalid_token(client):
    '''Испорченный refresh-токен — 401.'''
    response = await client.post(
        f'{PREFIX}/refresh', json={'refresh_token': 'garbage'}
    )
    assert response.status_code == 401


async def test_refresh_unknown_user(client):
    '''Refresh-токен несуществующего пользователя — 401.'''
    token = create_refresh_token(999999)
    response = await client.post(
        f'{PREFIX}/refresh', json={'refresh_token': token}
    )
    assert response.status_code == 401


async def test_refresh_invalid_sub(client):
    '''Refresh-токен с некорректным идентификатором пользователя — 401.'''
    token = _create_token('not-a-number', 'refresh', timedelta(minutes=5))
    response = await client.post(
        f'{PREFIX}/refresh', json={'refresh_token': token}
    )
    assert response.status_code == 401


async def test_change_password_success(client):
    '''Смена пароля: старый перестаёт работать, новый работает.'''
    await create_user('alice')
    tokens = await login(client, 'alice', DEFAULT_PASSWORD)
    headers = {'Authorization': f'Bearer {tokens["access_token"]}'}

    response = await client.post(
        f'{PREFIX}/change-password',
        json={
            'old_password': DEFAULT_PASSWORD,
            'new_password': 'New-P@ssw0rd',
        },
        headers=headers,
    )
    assert response.status_code == 204

    # Старый пароль больше не подходит
    old_login = await client.post(
        f'{PREFIX}/login',
        json={'username': 'alice', 'password': DEFAULT_PASSWORD},
    )
    assert old_login.status_code == 401
    # Новый пароль работает
    await login(client, 'alice', 'New-P@ssw0rd')


async def test_change_password_wrong_old(client):
    '''Смена пароля с неверным текущим паролем — 400.'''
    await create_user('alice')
    tokens = await login(client, 'alice', DEFAULT_PASSWORD)
    headers = {'Authorization': f'Bearer {tokens["access_token"]}'}
    response = await client.post(
        f'{PREFIX}/change-password',
        json={'old_password': 'wrong', 'new_password': 'New-P@ssw0rd'},
        headers=headers,
    )
    assert response.status_code == 400


async def test_change_password_requires_auth(client):
    '''Смена пароля без токена — 401.'''
    response = await client.post(
        f'{PREFIX}/change-password',
        json={'old_password': 'x', 'new_password': 'New-P@ssw0rd'},
    )
    assert response.status_code == 401
