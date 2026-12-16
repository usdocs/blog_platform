'''Тесты слоя доступа к данным: подсчёт статистики статьи одним запросом.'''

from app.db.session import async_session_factory
from app.repositories.articles import ArticleRepository
from tests.helpers import (
    create_article,
    create_category,
    create_comment,
    create_like,
    create_user,
)


async def test_count_for_returns_counters():
    '''Один запрос считает лайки и комментарии статьи.'''
    author_id = await create_user('author')
    liker_id = await create_user('liker')
    category_id = await create_category()
    article_id = await create_article(author_id, category_id)
    await create_like(article_id, liker_id)
    await create_comment(article_id, author_id)

    async with async_session_factory() as db:
        repo = ArticleRepository(db)
        assert await repo.count_for(article_id) == (1, 1)


async def test_count_for_empty_statistics():
    '''Статья без лайков и комментариев даёт нули, а не ``None``.'''
    author_id = await create_user('author')
    category_id = await create_category()
    article_id = await create_article(author_id, category_id)

    async with async_session_factory() as db:
        repo = ArticleRepository(db)
        assert await repo.count_for(article_id) == (0, 0)


async def test_count_for_missing_article():
    '''Несуществующая статья даёт ``None`` (это основание для 404).'''
    async with async_session_factory() as db:
        repo = ArticleRepository(db)
        assert await repo.count_for(999999) is None
