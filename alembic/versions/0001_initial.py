'''Начальная миграция: создание всех таблиц проекта.

Revision ID: 0001
Revises:
Create Date: 2026-12-13

'''
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op  # type: ignore[attr-defined]

from app.core.enums import (
    ArticleStatus,
    CommentStatus,
    Sentiment,
    UserRole,
)

# Идентификаторы ревизии Alembic
revision: str = '0001'
down_revision: Union[str, None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    '''Создаёт таблицы users, categories, articles, comments, likes.

    Порядок создания важен: сначала таблицы, на которые ссылаются внешние
    ключи (users, categories), затем зависимые (articles), и в конце —
    comments и likes.
    '''
    # --- Пользователи ---
    op.create_table(
        'users',
        sa.Column('id', sa.Integer(), primary_key=True),
        sa.Column('username', sa.String(150), nullable=False),
        sa.Column('first_name', sa.String(150), nullable=False),
        sa.Column('last_name', sa.String(150), nullable=False),
        sa.Column('password_hash', sa.String(255), nullable=False),
        # Enum хранится как VARCHAR (native_enum=False), чтобы не зависеть
        # от типа enum конкретной СУБД и упростить изменение списка ролей.
        sa.Column(
            'role',
            sa.Enum(UserRole, native_enum=False, length=20),
            nullable=False,
        ),
        sa.Column(
            'created_at',
            sa.DateTime(timezone=True),
            server_default=sa.text('now()'),
            nullable=False,
        ),
    )
    # Уникальный индекс на логин: быстрый поиск и гарантия уникальности
    op.create_index('ix_users_username', 'users', ['username'], unique=True)

    # --- Категории ---
    op.create_table(
        'categories',
        sa.Column('id', sa.Integer(), primary_key=True),
        sa.Column('name', sa.String(200), nullable=False),
        sa.Column(
            'created_at',
            sa.DateTime(timezone=True),
            server_default=sa.text('now()'),
            nullable=False,
        ),
    )
    op.create_index('ix_categories_name', 'categories', ['name'], unique=True)

    # --- Статьи ---
    op.create_table(
        'articles',
        sa.Column('id', sa.Integer(), primary_key=True),
        sa.Column('title', sa.String(200), nullable=False),
        sa.Column('content', sa.Text(), nullable=False),
        # RESTRICT — категорию со статьями нельзя удалить
        sa.Column(
            'category_id',
            sa.Integer(),
            sa.ForeignKey('categories.id', ondelete='RESTRICT'),
            nullable=False,
        ),
        # CASCADE — при удалении пользователя удаляются его статьи
        sa.Column(
            'author_id',
            sa.Integer(),
            sa.ForeignKey('users.id', ondelete='CASCADE'),
            nullable=False,
        ),
        sa.Column(
            'status',
            sa.Enum(ArticleStatus, native_enum=False, length=20),
            nullable=False,
        ),
        sa.Column(
            'sentiment',
            sa.Enum(Sentiment, native_enum=False, length=20),
            nullable=True,
        ),
        sa.Column('age_rating', sa.Integer(), nullable=False),
        # updated_at обновляется на уровне ORM (onupdate), в БД задан дефолт
        sa.Column(
            'updated_at',
            sa.DateTime(timezone=True),
            server_default=sa.text('now()'),
            nullable=False,
        ),
        sa.Column(
            'created_at',
            sa.DateTime(timezone=True),
            server_default=sa.text('now()'),
            nullable=False,
        ),
    )
    op.create_index('ix_articles_title', 'articles', ['title'])
    op.create_index('ix_articles_category_id', 'articles', ['category_id'])
    op.create_index('ix_articles_author_id', 'articles', ['author_id'])

    # --- Комментарии ---
    op.create_table(
        'comments',
        sa.Column('id', sa.Integer(), primary_key=True),
        sa.Column('text', sa.Text(), nullable=False),
        sa.Column(
            'article_id',
            sa.Integer(),
            sa.ForeignKey('articles.id', ondelete='CASCADE'),
            nullable=False,
        ),
        sa.Column(
            'author_id',
            sa.Integer(),
            sa.ForeignKey('users.id', ondelete='CASCADE'),
            nullable=False,
        ),
        sa.Column(
            'status',
            sa.Enum(CommentStatus, native_enum=False, length=20),
            nullable=False,
        ),
        sa.Column(
            'created_at',
            sa.DateTime(timezone=True),
            server_default=sa.text('now()'),
            nullable=False,
        ),
    )
    op.create_index('ix_comments_article_id', 'comments', ['article_id'])
    op.create_index('ix_comments_author_id', 'comments', ['author_id'])

    # --- Лайки ---
    op.create_table(
        'likes',
        sa.Column('id', sa.Integer(), primary_key=True),
        sa.Column(
            'article_id',
            sa.Integer(),
            sa.ForeignKey('articles.id', ondelete='CASCADE'),
            nullable=False,
        ),
        sa.Column(
            'user_id',
            sa.Integer(),
            sa.ForeignKey('users.id', ondelete='CASCADE'),
            nullable=False,
        ),
        sa.Column(
            'created_at',
            sa.DateTime(timezone=True),
            server_default=sa.text('now()'),
            nullable=False,
        ),
        # Один пользователь — не более одного лайка на статью
        sa.UniqueConstraint(
            'article_id',
            'user_id',
            name='uq_likes_article_user',
        ),
    )
    op.create_index('ix_likes_article_id', 'likes', ['article_id'])
    op.create_index('ix_likes_user_id', 'likes', ['user_id'])


def downgrade() -> None:
    '''Удаляет таблицы в порядке, обратном созданию.'''
    # Сначала зависимые таблицы, затем — независимые
    op.drop_index('ix_likes_user_id', table_name='likes')
    op.drop_index('ix_likes_article_id', table_name='likes')
    op.drop_table('likes')

    op.drop_index('ix_comments_author_id', table_name='comments')
    op.drop_index('ix_comments_article_id', table_name='comments')
    op.drop_table('comments')

    op.drop_index('ix_articles_author_id', table_name='articles')
    op.drop_index('ix_articles_category_id', table_name='articles')
    op.drop_index('ix_articles_title', table_name='articles')
    op.drop_table('articles')

    op.drop_index('ix_categories_name', table_name='categories')
    op.drop_table('categories')

    op.drop_index('ix_users_username', table_name='users')
    op.drop_table('users')
