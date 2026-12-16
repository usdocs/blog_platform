'''Тесты эндпоинтов комментариев и их модерации.'''

from app.core.enums import CommentStatus, UserRole
from tests.helpers import (
    DEFAULT_PASSWORD,
    auth_headers,
    create_article,
    create_category,
    create_comment,
    create_user,
)

PREFIX = '/api/v1'


async def _article_with_author():
    '''Создаёт автора и статью, возвращает (author_id, article_id).'''
    author_id = await create_user('author')
    category_id = await create_category()
    article_id = await create_article(author_id, category_id)
    return author_id, article_id


async def test_create_comment_pending(client):
    '''Новый комментарий создаётся со статусом pending.'''
    _, article_id = await _article_with_author()
    await create_user('commenter')
    headers = await auth_headers(client, 'commenter', DEFAULT_PASSWORD)

    response = await client.post(
        f'{PREFIX}/articles/{article_id}/comments',
        json={'text': 'Отличная статья'},
        headers=headers,
    )
    assert response.status_code == 201, response.text
    data = response.json()
    assert data['status'] == 'pending'
    assert data['author_username'] == 'commenter'
    # 201 Created содержит Location с URI созданного комментария
    assert response.headers['location'] == f'/api/v1/comments/{data["id"]}'


async def test_create_comment_requires_auth(client):
    '''Комментарий без токена — 401.'''
    _, article_id = await _article_with_author()
    response = await client.post(
        f'{PREFIX}/articles/{article_id}/comments',
        json={'text': 'Комментарий'},
    )
    assert response.status_code == 401


async def test_create_comment_unknown_article(client):
    '''Комментарий к несуществующей статье — 404.'''
    await create_user('commenter')
    headers = await auth_headers(client, 'commenter', DEFAULT_PASSWORD)
    response = await client.post(
        f'{PREFIX}/articles/9999/comments',
        json={'text': 'Комментарий'},
        headers=headers,
    )
    assert response.status_code == 404


async def test_list_comments_public_only_approved(client):
    '''Публично видны только одобренные комментарии.'''
    author_id, article_id = await _article_with_author()
    await create_comment(
        article_id, author_id, 'Одобрен', CommentStatus.approved
    )
    await create_comment(
        article_id, author_id, 'Ожидает', CommentStatus.pending
    )
    await create_comment(
        article_id, author_id, 'Отклонён', CommentStatus.rejected
    )

    response = await client.get(f'{PREFIX}/articles/{article_id}/comments')
    data = response.json()
    assert data['total'] == 1
    assert data['items'][0]['text'] == 'Одобрен'


async def test_list_comments_moderator_all(client):
    '''Модератор видит все комментарии.'''
    author_id, article_id = await _article_with_author()
    await create_user('mod', role=UserRole.moderator)
    await create_comment(
        article_id, author_id, 'Одобрен', CommentStatus.approved
    )
    await create_comment(
        article_id, author_id, 'Ожидает', CommentStatus.pending
    )

    headers = await auth_headers(client, 'mod', DEFAULT_PASSWORD)
    response = await client.get(
        f'{PREFIX}/articles/{article_id}/comments', headers=headers
    )
    assert response.json()['total'] == 2


async def test_list_comments_filter_by_status(client):
    '''Модератор может фильтровать по статусу модерации.'''
    author_id, article_id = await _article_with_author()
    await create_user('mod', role=UserRole.moderator)
    await create_comment(
        article_id, author_id, 'Одобрен', CommentStatus.approved
    )
    await create_comment(
        article_id, author_id, 'Ожидает', CommentStatus.pending
    )

    headers = await auth_headers(client, 'mod', DEFAULT_PASSWORD)
    response = await client.get(
        f'{PREFIX}/articles/{article_id}/comments',
        params={'status': 'pending'},
        headers=headers,
    )
    data = response.json()
    assert data['total'] == 1
    assert data['items'][0]['text'] == 'Ожидает'


async def test_read_approved_comment_public(client):
    '''Одобренный комментарий доступен без авторизации.'''
    author_id, article_id = await _article_with_author()
    comment_id = await create_comment(article_id, author_id, 'Одобрен')

    response = await client.get(f'{PREFIX}/comments/{comment_id}')
    assert response.status_code == 200


async def test_read_pending_comment_by_author(client):
    '''Автор комментария видит свой ожидающий комментарий.'''
    author_id, article_id = await _article_with_author()
    comment_id = await create_comment(
        article_id, author_id, 'Ожидает', CommentStatus.pending
    )

    headers = await auth_headers(client, 'author', DEFAULT_PASSWORD)
    response = await client.get(
        f'{PREFIX}/comments/{comment_id}', headers=headers
    )
    assert response.status_code == 200


async def test_read_pending_comment_by_other_forbidden(client):
    '''Чужой ожидающий комментарий недоступен.'''
    author_id, article_id = await _article_with_author()
    await create_user('other')
    comment_id = await create_comment(
        article_id, author_id, 'Ожидает', CommentStatus.pending
    )

    headers = await auth_headers(client, 'other', DEFAULT_PASSWORD)
    response = await client.get(
        f'{PREFIX}/comments/{comment_id}', headers=headers
    )
    assert response.status_code == 404


async def test_read_comment_not_found(client):
    '''Несуществующий комментарий — 404.'''
    response = await client.get(f'{PREFIX}/comments/9999')
    assert response.status_code == 404


async def test_update_own_comment_resets_to_pending(client):
    '''Редактирование комментария возвращает его в pending.'''
    author_id, article_id = await _article_with_author()
    comment_id = await create_comment(article_id, author_id, 'Одобрен')

    headers = await auth_headers(client, 'author', DEFAULT_PASSWORD)
    response = await client.patch(
        f'{PREFIX}/comments/{comment_id}',
        json={'text': 'Изменён'},
        headers=headers,
    )
    assert response.status_code == 200
    assert response.json()['text'] == 'Изменён'
    assert response.json()['status'] == 'pending'


async def test_update_comment_empty_body_422(client):
    '''PATCH комментария без text — 422: пустое тело ловит схема.'''
    author_id, article_id = await _article_with_author()
    comment_id = await create_comment(article_id, author_id, 'Текст')

    headers = await auth_headers(client, 'author', DEFAULT_PASSWORD)
    response = await client.patch(
        f'{PREFIX}/comments/{comment_id}', json={}, headers=headers
    )
    assert response.status_code == 422


async def test_update_comment_null_text_422(client):
    '''PATCH комментария с явным null в text — 422.'''
    author_id, article_id = await _article_with_author()
    comment_id = await create_comment(article_id, author_id, 'Текст')

    headers = await auth_headers(client, 'author', DEFAULT_PASSWORD)
    response = await client.patch(
        f'{PREFIX}/comments/{comment_id}',
        json={'text': None},
        headers=headers,
    )
    assert response.status_code == 422


async def test_update_other_comment_forbidden(client):
    '''Пользователь не может редактировать чужой комментарий.'''
    author_id, article_id = await _article_with_author()
    await create_user('other')
    comment_id = await create_comment(article_id, author_id, 'Одобрен')

    headers = await auth_headers(client, 'other', DEFAULT_PASSWORD)
    response = await client.patch(
        f'{PREFIX}/comments/{comment_id}',
        json={'text': 'Взлом'},
        headers=headers,
    )
    assert response.status_code == 403


async def test_delete_own_comment(client):
    '''Автор может удалить свой комментарий.'''
    author_id, article_id = await _article_with_author()
    comment_id = await create_comment(article_id, author_id, 'Одобрен')

    headers = await auth_headers(client, 'author', DEFAULT_PASSWORD)
    response = await client.delete(
        f'{PREFIX}/comments/{comment_id}', headers=headers
    )
    assert response.status_code == 204


async def test_delete_other_comment_forbidden(client):
    '''Пользователь не может удалить чужой комментарий.'''
    author_id, article_id = await _article_with_author()
    await create_user('other')
    comment_id = await create_comment(article_id, author_id, 'Одобрен')

    headers = await auth_headers(client, 'other', DEFAULT_PASSWORD)
    response = await client.delete(
        f'{PREFIX}/comments/{comment_id}', headers=headers
    )
    assert response.status_code == 403


async def test_moderate_approve(client):
    '''Модератор может одобрить комментарий.'''
    author_id, article_id = await _article_with_author()
    await create_user('mod', role=UserRole.moderator)
    comment_id = await create_comment(
        article_id, author_id, 'Ожидает', CommentStatus.pending
    )

    headers = await auth_headers(client, 'mod', DEFAULT_PASSWORD)
    response = await client.patch(
        f'{PREFIX}/comments/{comment_id}/moderate',
        json={'status': 'approved'},
        headers=headers,
    )
    assert response.status_code == 200
    assert response.json()['status'] == 'approved'


async def test_moderate_reject(client):
    '''Модератор может отклонить комментарий.'''
    author_id, article_id = await _article_with_author()
    await create_user('mod', role=UserRole.moderator)
    comment_id = await create_comment(
        article_id, author_id, 'Ожидает', CommentStatus.pending
    )

    headers = await auth_headers(client, 'mod', DEFAULT_PASSWORD)
    response = await client.patch(
        f'{PREFIX}/comments/{comment_id}/moderate',
        json={'status': 'rejected'},
        headers=headers,
    )
    assert response.json()['status'] == 'rejected'


async def test_moderate_as_user_forbidden(client):
    '''Обычный пользователь не может модерировать.'''
    author_id, article_id = await _article_with_author()
    await create_user('plain')
    comment_id = await create_comment(
        article_id, author_id, 'Ожидает', CommentStatus.pending
    )

    headers = await auth_headers(client, 'plain', DEFAULT_PASSWORD)
    response = await client.patch(
        f'{PREFIX}/comments/{comment_id}/moderate',
        json={'status': 'approved'},
        headers=headers,
    )
    assert response.status_code == 403


async def test_moderate_with_pending_status_invalid(client):
    '''Модерация со статусом pending запрещена валидацией (422).'''
    author_id, article_id = await _article_with_author()
    await create_user('mod', role=UserRole.moderator)
    comment_id = await create_comment(
        article_id, author_id, 'Ожидает', CommentStatus.pending
    )

    headers = await auth_headers(client, 'mod', DEFAULT_PASSWORD)
    response = await client.patch(
        f'{PREFIX}/comments/{comment_id}/moderate',
        json={'status': 'pending'},
        headers=headers,
    )
    assert response.status_code == 422
