'''Сквозной (E2E) тест полного сценария использования платформы.

В отличие от остальных тестов, проверяющих отдельные эндпоинты, здесь
проигрывается целый пользовательский путь: регистрация → создание категории
администратором → публикация статьи → комментарий и его модерация → лайк →
проверка статистики и счётчиков → обновление токена → смена пароля.
'''

from app.core.enums import UserRole
from tests.helpers import DEFAULT_PASSWORD, create_user

API = '/api/v1'


async def test_full_blog_flow(client):
    '''Полный жизненный цикл: от регистрации до статистики.'''
    # 1. Регистрация автора через API
    register = await client.post(
        f'{API}/auth/register',
        json={
            'username': 'author',
            'password': DEFAULT_PASSWORD,
            'first_name': 'Автор',
            'last_name': 'Авторов',
        },
    )
    assert register.status_code == 201

    # 2. Администратор и модератор создаются напрямую в БД (упрощение теста)
    await create_user('admin', role=UserRole.admin)
    await create_user('moderator', role=UserRole.moderator)

    # 3. Вход автора
    author_tokens = (
        await client.post(
            f'{API}/auth/login',
            json={'username': 'author', 'password': DEFAULT_PASSWORD},
        )
    ).json()
    author_headers = {
        'Authorization': f'Bearer {author_tokens["access_token"]}',
    }

    # 4. Администратор создаёт категорию
    admin_tokens = (
        await client.post(
            f'{API}/auth/login',
            json={'username': 'admin', 'password': DEFAULT_PASSWORD},
        )
    ).json()
    admin_headers = {'Authorization': f'Bearer {admin_tokens["access_token"]}'}

    category_resp = await client.post(
        f'{API}/categories',
        json={'name': 'Технологии'},
        headers=admin_headers,
    )
    assert category_resp.status_code == 201
    category_id = category_resp.json()['id']

    # 5. Автор публикует статью
    article_resp = await client.post(
        f'{API}/articles',
        json={
            'title': 'Первый пост',
            'content': 'Это отличный и прекрасный пост о технологиях',
            'category_id': category_id,
            'status': 'published',
        },
        headers=author_headers,
    )
    assert article_resp.status_code == 201
    article_id = article_resp.json()['id']
    # Тональность вычислена автоматически
    assert article_resp.json()['sentiment'] == 'positive'

    # 6. Другой пользователь регистрируется и комментирует
    await client.post(
        f'{API}/auth/register',
        json={
            'username': 'reader',
            'password': DEFAULT_PASSWORD,
            'first_name': 'Читатель',
            'last_name': 'Читателев',
        },
    )
    reader_tokens = (
        await client.post(
            f'{API}/auth/login',
            json={'username': 'reader', 'password': DEFAULT_PASSWORD},
        )
    ).json()
    reader_headers = {
        'Authorization': f'Bearer {reader_tokens["access_token"]}',
    }

    comment_resp = await client.post(
        f'{API}/articles/{article_id}/comments',
        json={'text': 'Отличная статья!'},
        headers=reader_headers,
    )
    assert comment_resp.status_code == 201
    comment_id = comment_resp.json()['id']
    # Новый комментарий ожидает модерации
    assert comment_resp.json()['status'] == 'pending'

    # 7. Публично комментарий ещё не виден
    public_comments = await client.get(
        f'{API}/articles/{article_id}/comments'
    )
    assert public_comments.json()['total'] == 0

    # 8. Модератор одобряет комментарий
    moderator_tokens = (
        await client.post(
            f'{API}/auth/login',
            json={'username': 'moderator', 'password': DEFAULT_PASSWORD},
        )
    ).json()
    moderator_headers = {
        'Authorization': f'Bearer {moderator_tokens["access_token"]}'
    }
    moderate = await client.patch(
        f'{API}/comments/{comment_id}/moderate',
        json={'status': 'approved'},
        headers=moderator_headers,
    )
    assert moderate.status_code == 200

    # 9. Теперь комментарий публично виден
    public_comments = await client.get(
        f'{API}/articles/{article_id}/comments'
    )
    assert public_comments.json()['total'] == 1

    # 10. Читатель ставит лайк статье
    like_resp = await client.post(
        f'{API}/articles/{article_id}/like', headers=reader_headers
    )
    assert like_resp.status_code == 201

    # 11. Статистика статьи корректна
    stats = await client.get(f'{API}/articles/{article_id}/statistics')
    assert stats.json()['likes_count'] == 1
    assert stats.json()['comments_count'] == 1

    # 12. Список статей содержит связи с автором и категорией
    listing = await client.get(f'{API}/articles')
    item = listing.json()['items'][0]
    assert item['author_username'] == 'author'
    assert item['category_name'] == 'Технологии'

    # 13. Обновление токена по refresh-токену
    refreshed = await client.post(
        f'{API}/auth/refresh',
        json={'refresh_token': author_tokens['refresh_token']},
    )
    assert refreshed.status_code == 200
    assert refreshed.json()['access_token'] != author_tokens['access_token']

    # 14. Смена пароля автором
    change = await client.post(
        f'{API}/auth/change-password',
        json={
            'old_password': DEFAULT_PASSWORD,
            'new_password': 'New-P@ssw0rd',
        },
        headers=author_headers,
    )
    assert change.status_code == 204

    # 15. Старый пароль не работает, новый — работает
    old_login = await client.post(
        f'{API}/auth/login',
        json={'username': 'author', 'password': DEFAULT_PASSWORD},
    )
    assert old_login.status_code == 401
    new_login = await client.post(
        f'{API}/auth/login',
        json={'username': 'author', 'password': 'New-P@ssw0rd'},
    )
    assert new_login.status_code == 200
