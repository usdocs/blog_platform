'''Тесты эндпоинтов статей (CRUD, фильтры, пагинация, статистика).'''

from app.core.enums import ArticleStatus, Sentiment, UserRole
from app.services.moderation import ModerationResult
from tests.helpers import (
    DEFAULT_PASSWORD,
    auth_headers,
    create_article,
    create_category,
    create_comment,
    create_like,
    create_user,
)

PREFIX = '/api/v1/articles'


async def test_create_article_published(client):
    '''Создание опубликованной статьи: тональность и возраст вычисляются.'''
    await create_user('alice')
    category_id = await create_category()
    headers = await auth_headers(client, 'alice', DEFAULT_PASSWORD)

    response = await client.post(
        PREFIX,
        json={
            'title': 'Прекрасный день',
            'content': 'Сегодня отличный день, я люблю этот мир',
            'category_id': category_id,
            'status': 'published',
        },
        headers=headers,
    )
    assert response.status_code == 201, response.text
    data = response.json()
    assert data['title'] == 'Прекрасный день'
    assert data['sentiment'] == 'positive'
    assert data['age_rating'] == 0
    assert data['author_username'] == 'alice'
    assert data['category_name'] == 'Технологии'


async def test_create_article_detects_age_rating(client, fake_moderation):
    '''Возрастное ограничение берётся из результата модерации.'''
    fake_moderation.result = ModerationResult(
        sentiment=Sentiment.neutral, age_rating=16,
    )
    await create_user('alice')
    category_id = await create_category()
    headers = await auth_headers(client, 'alice', DEFAULT_PASSWORD)

    response = await client.post(
        PREFIX,
        json={
            'title': 'Мрачный рассказ',
            'content': 'В сцене есть кровь, насилие и убийство',
            'category_id': category_id,
            'status': 'published',
        },
        headers=headers,
    )
    assert response.status_code == 201
    assert response.json()['age_rating'] == 16


async def test_create_article_requires_auth(client):
    '''Создание статьи без токена — 401.'''
    category_id = await create_category()
    response = await client.post(
        PREFIX,
        json={'title': 'X', 'content': 'Y', 'category_id': category_id},
    )
    assert response.status_code == 401


async def test_create_article_unknown_category(client):
    '''Создание статьи в несуществующей категории — 404.'''
    await create_user('alice')
    headers = await auth_headers(client, 'alice', DEFAULT_PASSWORD)
    response = await client.post(
        PREFIX,
        json={'title': 'X', 'content': 'Y', 'category_id': 9999},
        headers=headers,
    )
    assert response.status_code == 404


async def test_list_articles_only_published(client):
    '''Публичный список содержит только опубликованные статьи.'''
    user_id = await create_user('alice')
    category_id = await create_category()
    await create_article(user_id, category_id, title='Публичная')
    await create_article(
        user_id, category_id, title='Черновик', status=ArticleStatus.draft
    )

    response = await client.get(PREFIX)
    data = response.json()
    assert data['total'] == 1
    assert data['items'][0]['title'] == 'Публичная'


async def test_list_articles_draft_visible_to_moderator(client):
    '''Модератор видит черновики в общем списке.'''
    await create_user('mod', role=UserRole.moderator)
    user_id = await create_user('alice')
    category_id = await create_category()
    await create_article(
        user_id, category_id, title='Черновик', status=ArticleStatus.draft
    )

    headers = await auth_headers(client, 'mod', DEFAULT_PASSWORD)
    response = await client.get(PREFIX, headers=headers)
    assert response.json()['total'] == 1


async def test_list_articles_filter_by_status(client):
    '''Модератор может фильтровать по статусу.'''
    await create_user('mod', role=UserRole.moderator)
    user_id = await create_user('alice')
    category_id = await create_category()
    await create_article(user_id, category_id, title='Публичная')
    await create_article(
        user_id, category_id, title='Черновик', status=ArticleStatus.draft
    )

    headers = await auth_headers(client, 'mod', DEFAULT_PASSWORD)
    response = await client.get(
        PREFIX, params={'status': 'draft'}, headers=headers
    )
    data = response.json()
    assert data['total'] == 1
    assert data['items'][0]['title'] == 'Черновик'


async def test_list_articles_filter_by_category(client):
    '''Фильтр по категории.'''
    user_id = await create_user('alice')
    first = await create_category('Наука')
    second = await create_category('Спорт')
    await create_article(user_id, first, title='Научная')
    await create_article(user_id, second, title='Спортивная')

    response = await client.get(PREFIX, params={'category_id': first})
    data = response.json()
    assert data['total'] == 1
    assert data['items'][0]['title'] == 'Научная'


async def test_list_articles_filter_by_author(client):
    '''Фильтр по автору.'''
    alice_id = await create_user('alice')
    bob_id = await create_user('bob')
    category_id = await create_category()
    await create_article(alice_id, category_id, title='От Алисы')
    await create_article(bob_id, category_id, title='От Боба')

    response = await client.get(PREFIX, params={'author_id': alice_id})
    data = response.json()
    assert data['total'] == 1
    assert data['items'][0]['title'] == 'От Алисы'


async def test_list_articles_filter_by_sentiment(client):
    '''Фильтр по тональности.'''
    user_id = await create_user('alice')
    category_id = await create_category()
    await create_article(
        user_id, category_id, title='Позитив', sentiment=Sentiment.positive
    )
    await create_article(
        user_id, category_id, title='Негатив', sentiment=Sentiment.negative
    )

    response = await client.get(PREFIX, params={'sentiment': 'positive'})
    data = response.json()
    assert data['total'] == 1
    assert data['items'][0]['title'] == 'Позитив'


async def test_list_articles_filter_by_age_rating(client):
    '''Фильтр по возрастному рейтингу.'''
    user_id = await create_user('alice')
    category_id = await create_category()
    await create_article(user_id, category_id, title='Для всех', age_rating=0)
    await create_article(user_id, category_id, title='Взрослым', age_rating=18)

    response = await client.get(PREFIX, params={'age_rating': 18})
    data = response.json()
    assert data['total'] == 1
    assert data['items'][0]['title'] == 'Взрослым'


async def test_list_articles_search(client):
    '''Поиск по названию и контенту.'''
    user_id = await create_user('alice')
    category_id = await create_category()
    await create_article(user_id, category_id, title='Питон', content='язык')
    await create_article(user_id, category_id, title='Другое', content='текст')

    response = await client.get(PREFIX, params={'search': 'питон'})
    assert response.json()['total'] == 1


async def test_list_articles_pagination(client):
    '''Пагинация: корректные total/page/size/pages.'''
    user_id = await create_user('alice')
    category_id = await create_category()
    for i in range(5):
        await create_article(user_id, category_id, title=f'Статья {i}')

    response = await client.get(PREFIX, params={'page': 2, 'size': 2})

    data = response.json()
    assert data['total'] == 5
    assert data['page'] == 2
    assert data['size'] == 2
    assert data['pages'] == 3
    assert len(data['items']) == 2


async def test_read_article(client):
    '''Получение опубликованной статьи с заполненными связями.'''
    user_id = await create_user('alice')
    category_id = await create_category()
    article_id = await create_article(user_id, category_id, title='Статья')

    response = await client.get(f'{PREFIX}/{article_id}')
    assert response.status_code == 200
    data = response.json()
    assert data['title'] == 'Статья'
    assert data['author_username'] == 'alice'


async def test_read_draft_by_author(client):
    '''Автор может читать свой черновик.'''
    user_id = await create_user('alice')
    category_id = await create_category()
    article_id = await create_article(
        user_id, category_id, status=ArticleStatus.draft
    )

    headers = await auth_headers(client, 'alice', DEFAULT_PASSWORD)
    response = await client.get(f'{PREFIX}/{article_id}', headers=headers)
    assert response.status_code == 200


async def test_read_draft_by_other_forbidden(client):
    '''Чужой черновик недоступен (404, чтобы не раскрывать факт).'''
    user_id = await create_user('alice')
    await create_user('bob')
    category_id = await create_category()
    article_id = await create_article(
        user_id, category_id, status=ArticleStatus.draft
    )

    headers = await auth_headers(client, 'bob', DEFAULT_PASSWORD)
    response = await client.get(f'{PREFIX}/{article_id}', headers=headers)
    assert response.status_code == 404


async def test_read_article_not_found(client):
    '''Несуществующая статья — 404.'''
    response = await client.get(f'{PREFIX}/9999')
    assert response.status_code == 404


async def test_update_own_article(client):
    '''Автор может обновить свою статью.'''
    user_id = await create_user('alice')
    category_id = await create_category()
    article_id = await create_article(user_id, category_id, title='Старая')

    headers = await auth_headers(client, 'alice', DEFAULT_PASSWORD)
    response = await client.patch(
        f'{PREFIX}/{article_id}', json={'title': 'Новая'}, headers=headers
    )
    assert response.status_code == 200
    assert response.json()['title'] == 'Новая'


async def test_update_empty_body_422(client):
    '''PATCH без единого поля — 422: обновлять нечего.'''
    user_id = await create_user('alice')
    category_id = await create_category()
    article_id = await create_article(user_id, category_id)

    headers = await auth_headers(client, 'alice', DEFAULT_PASSWORD)
    response = await client.patch(
        f'{PREFIX}/{article_id}', json={}, headers=headers
    )
    assert response.status_code == 422


async def test_update_all_null_422(client):
    '''PATCH с явными null во всех полях — 422: обновлять нечего.'''
    user_id = await create_user('alice')
    category_id = await create_category()
    article_id = await create_article(user_id, category_id, title='Было')

    headers = await auth_headers(client, 'alice', DEFAULT_PASSWORD)
    response = await client.patch(
        f'{PREFIX}/{article_id}',
        json={'title': None, 'content': None, 'status': None},
        headers=headers,
    )
    assert response.status_code == 422

    # Статья не изменилась: заголовок на месте.
    response = await client.get(
        f'{PREFIX}/{article_id}', headers=headers
    )
    assert response.json()['title'] == 'Было'


async def test_update_recomputes_sentiment(client, fake_moderation):
    '''Изменение контента пересчитывает тональность.'''
    fake_moderation.result = ModerationResult(
        sentiment=Sentiment.negative, age_rating=0,
    )
    user_id = await create_user('alice')
    category_id = await create_category()
    article_id = await create_article(
        user_id,
        category_id,
        content='нейтральный текст',
        sentiment=Sentiment.neutral,
    )

    headers = await auth_headers(client, 'alice', DEFAULT_PASSWORD)
    response = await client.patch(
        f'{PREFIX}/{article_id}',
        json={'content': 'это ужасно и печально'},
        headers=headers,
    )
    assert response.status_code == 200
    assert response.json()['sentiment'] == 'negative'


async def test_update_article_change_category(client):
    '''Обновление категории статьи.'''
    user_id = await create_user('alice')
    first = await create_category('Наука')
    second = await create_category('Спорт')
    article_id = await create_article(user_id, first)

    headers = await auth_headers(client, 'alice', DEFAULT_PASSWORD)
    response = await client.patch(
        f'{PREFIX}/{article_id}',
        json={'category_id': second},
        headers=headers,
    )
    assert response.status_code == 200
    assert response.json()['category_id'] == second
    assert response.json()['category_name'] == 'Спорт'


async def test_update_article_change_status(client):
    '''Обновление статуса статьи (публикация черновика).'''
    user_id = await create_user('alice')
    category_id = await create_category()
    article_id = await create_article(
        user_id, category_id, status=ArticleStatus.draft
    )

    headers = await auth_headers(client, 'alice', DEFAULT_PASSWORD)
    response = await client.patch(
        f'{PREFIX}/{article_id}',
        json={'status': 'published'},
        headers=headers,
    )
    assert response.status_code == 200
    assert response.json()['status'] == 'published'


async def test_update_other_article_forbidden(client):
    '''Пользователь не может обновить чужую статью.'''
    user_id = await create_user('alice')
    await create_user('bob')
    category_id = await create_category()
    article_id = await create_article(user_id, category_id)

    headers = await auth_headers(client, 'bob', DEFAULT_PASSWORD)
    response = await client.patch(
        f'{PREFIX}/{article_id}', json={'title': 'Взлом'}, headers=headers
    )
    assert response.status_code == 403


async def test_delete_own_article(client):
    '''Автор может удалить свою статью.'''
    user_id = await create_user('alice')
    category_id = await create_category()
    article_id = await create_article(user_id, category_id)

    headers = await auth_headers(client, 'alice', DEFAULT_PASSWORD)
    response = await client.delete(f'{PREFIX}/{article_id}', headers=headers)
    assert response.status_code == 204
    assert (await client.get(f'{PREFIX}/{article_id}')).status_code == 404


async def test_delete_other_article_forbidden(client):
    '''Пользователь не может удалить чужую статью.'''
    user_id = await create_user('alice')
    await create_user('bob')
    category_id = await create_category()
    article_id = await create_article(user_id, category_id)

    headers = await auth_headers(client, 'bob', DEFAULT_PASSWORD)
    response = await client.delete(f'{PREFIX}/{article_id}', headers=headers)
    assert response.status_code == 403


async def test_article_statistics(client):
    '''Статистика: количество лайков и комментариев.'''
    author_id = await create_user('author')
    liker_id = await create_user('liker')
    category_id = await create_category()
    article_id = await create_article(author_id, category_id)
    await create_like(article_id, liker_id)
    await create_comment(article_id, author_id)

    response = await client.get(f'{PREFIX}/{article_id}/statistics')
    assert response.status_code == 200
    data = response.json()
    assert data['likes_count'] == 1
    assert data['comments_count'] == 1


async def test_article_statistics_not_found(client):
    '''Статистика несуществующей статьи — 404.'''
    response = await client.get(f'{PREFIX}/9999/statistics')
    assert response.status_code == 404
