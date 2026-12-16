'''Тесты заполнения базы демонстрационными данными.

Хеширование паролей подменяется быстрой заглушкой, чтобы тесты не тратили
несколько секунд на Argon2: сам алгоритм отдельно проверяется в
``test_security.py``.
'''

from app.db.session import async_session_factory
from app.seed import seed_database

EMPTY_RESULT = {
    'users': 0,
    'categories': 0,
    'articles': 0,
    'comments': 0,
    'likes': 0,
}


async def test_seed_database_fills_all_entities(monkeypatch):
    '''Первичный запуск создаёт все сущности в заявленном количестве.'''
    monkeypatch.setattr(
        'app.seed.hash_password',
        lambda password: f'fast:{password}',
    )
    async with async_session_factory() as db:
        result = await seed_database(db)
    assert result == {
        'users': 4,
        'categories': 4,
        'articles': 6,
        'comments': 5,
        'likes': 6,
    }


async def test_seed_database_skips_when_seeded(monkeypatch):
    '''Повторный запуск без reset не дублирует данные.'''
    monkeypatch.setattr(
        'app.seed.hash_password',
        lambda password: f'fast:{password}',
    )
    async with async_session_factory() as db:
        await seed_database(db)
        result = await seed_database(db)

    assert result == EMPTY_RESULT


async def test_seed_database_reset_recreates(monkeypatch):
    '''Запуск с reset очищает таблицы и заполняет их заново.'''
    monkeypatch.setattr(
        'app.seed.hash_password',
        lambda password: f'fast:{password}',
    )
    async with async_session_factory() as db:
        await seed_database(db)
        result = await seed_database(db, reset=True)

    assert result['users'] == 4

    assert result['articles'] == 6
