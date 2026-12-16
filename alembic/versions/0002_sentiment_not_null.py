'''Тональность статьи становится обязательной: ``articles.sentiment`` NOT NULL.

Статья создаётся только после успешной модерации, поэтому значения ``NULL``
в колонке ``sentiment`` больше не появляется: тональность либо вычислена,
либо создание статьи не состоялось (502/503). Миграция приводит схему БД
в соответствие этому инварианту.

Revision ID: 0002
Revises: 0001
Create Date: 2026-12-16

'''
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op  # type: ignore[attr-defined]

# Идентификаторы ревизии Alembic
revision: str = '0002'
down_revision: Union[str, None] = '0001'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    '''Заполняет пропуски и делает колонку ``sentiment`` обязательной.'''
    # Существующие строки (если они появились до инварианта) получают
    # безопасное значение по умолчанию — нейтральную тональность.
    op.execute(
        "UPDATE articles SET sentiment = 'neutral' WHERE sentiment IS NULL"
    )

    op.alter_column(
        'articles',
        'sentiment',
        existing_type=sa.Enum(length=20, name='sentiment'),
        nullable=False,
    )


def downgrade() -> None:
    '''Возвращает колонке ``sentiment`` возможность хранить ``NULL``.'''
    op.alter_column(
        'articles',
        'sentiment',
        existing_type=sa.Enum(length=20, name='sentiment'),
        nullable=True,
    )
