'''Тесты автоматического применения миграций Alembic (с ретраями).

Команда ``alembic upgrade`` подменяется заглушкой, поэтому тесты не требуют
живого подключения к БД и выполняются мгновенно.
'''

import pytest

from app.db import init_db


def test_run_migrations_retries_then_succeeds(monkeypatch):
    '''Миграция повторяется после временного сбоя и завершается успешно.'''
    calls = []

    def fake_upgrade(config, revision):
        calls.append(revision)
        if len(calls) == 1:
            raise RuntimeError('СУБД ещё не готова')

    monkeypatch.setattr(init_db.command, 'upgrade', fake_upgrade)

    init_db._run_migrations_sync(max_retries=3, retry_interval=0)
    assert len(calls) == 2


def test_run_migrations_raises_after_retries(monkeypatch):
    '''После исчерпания всех попыток исключение пробрасывается наружу.'''
    def fake_upgrade(config, revision):
        raise RuntimeError('постоянный сбой')

    monkeypatch.setattr(init_db.command, 'upgrade', fake_upgrade)

    with pytest.raises(RuntimeError):
        init_db._run_migrations_sync(max_retries=2, retry_interval=0)
