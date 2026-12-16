'''CLI-команда для заполнения базы данных тестовыми данными.

Запуск:
    uv run python scripts/seed.py            # заполнить, если БД пуста
    uv run python scripts/seed.py --reset    # очистить и заполнить заново

Из контейнера:
    docker compose exec app python scripts/seed.py
'''

import argparse
import asyncio
import sys
from pathlib import Path

# Добавляем корень проекта в sys.path, чтобы импортировать пакет app
# независимо от текущего рабочего каталога.
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.db.session import async_session_factory  # noqa: E402
from app.seed import seed_database  # noqa: E402


async def _main(reset: bool) -> None:
    async with async_session_factory() as db:
        counts = await seed_database(db, reset=reset)
    if sum(counts.values()) == 0:
        print('База данных уже заполнена. Используйте --reset для перезаписи.')
        return

    print('База данных заполнена тестовыми данными:')
    for name, value in counts.items():
        print(f'  {name}: {value}')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(
        description='Заполнение БД тестовыми данными'
    )
    parser.add_argument(
        '--reset',
        action='store_true',
        help='Очистить таблицы перед заполнением',
    )
    args = parser.parse_args()
    asyncio.run(_main(reset=args.reset))
