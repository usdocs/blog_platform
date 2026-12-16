'''Тесты валидации схем (Pydantic) и типов полей.'''

import pytest
from pydantic import ValidationError

from app.schemas.article import ArticleCreate
from app.schemas.category import CategoryCreate
from app.schemas.comment import CommentCreate, CommentModerate
from app.schemas.user import UserCreate
from app.core.enums import CommentStatus


class TestNonEmptyTextField:
    '''Текстовые поля: стрип пробелов и запрет пустого значения.'''

    def test_strips_whitespace(self):
        '''Ведущие и завершающие пробелы срезаются.'''
        article = ArticleCreate(
            title='  привет  ', content='текст', category_id=1)
        assert article.title == 'привет'

    def test_rejects_blank(self):
        '''Строка из одних пробелов отвергается как пустая.'''
        with pytest.raises(ValidationError):
            ArticleCreate(title='   ', content='текст', category_id=1)

    def test_rejects_empty(self):
        '''Пустая строка отвергается.'''
        with pytest.raises(ValidationError):
            ArticleCreate(title='', content='текст', category_id=1)


class TestUserSchemas:
    '''Тесты схем пользователя.'''

    def test_short_password_rejected(self):
        with pytest.raises(ValidationError):
            UserCreate(
                username='alice',
                password='short',
                first_name='Алиса',
                last_name='Иванова',
            )

    def test_short_username_rejected(self):

        with pytest.raises(ValidationError):
            UserCreate(
                username='ab',
                password='Passw0rd!',
                first_name='Алиса',
                last_name='Иванова',
            )

    def test_blank_first_name_rejected(self):

        with pytest.raises(ValidationError):
            UserCreate(
                username='alice',
                password='Passw0rd!',
                first_name='   ',
                last_name='Иванова',
            )


class TestArticleSchemas:
    '''Тесты схем статьи.'''

    def test_blank_title_rejected(self):
        with pytest.raises(ValidationError):
            ArticleCreate(title='   ', content='Текст', category_id=1)

    def test_blank_content_rejected(self):

        with pytest.raises(ValidationError):
            ArticleCreate(title='Заголовок', content=' ', category_id=1)


class TestCategorySchemas:
    '''Тесты схем категории.'''

    def test_blank_name_rejected(self):
        with pytest.raises(ValidationError):
            CategoryCreate(name='   ')


class TestCommentSchemas:
    '''Тесты схем комментария.'''

    def test_blank_comment_rejected(self):
        with pytest.raises(ValidationError):
            CommentCreate(text='   ')

    def test_moderate_pending_rejected(self):
        '''Модерация не может установить статус pending.'''
        with pytest.raises(ValidationError):
            CommentModerate(status=CommentStatus.pending)

    def test_moderate_approved_ok(self):

        assert CommentModerate(
            status=CommentStatus.approved).status == 'approved'
