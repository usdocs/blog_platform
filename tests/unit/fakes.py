'''Фейковые репозитории и фабрики объектов для юнит-тестов сервисов.

Юнит-тесты (по пирамиде тестов из лекции) проверяют сервисы изолированно:
без FastAPI, без HTTP и без подключения к базе данных. Вместо репозиториев
используются подмены, записывающие вызовы и возвращающие фиктивные объекты.
'''

from datetime import datetime
from types import SimpleNamespace

from app.core.enums import ArticleStatus, CommentStatus, Sentiment, UserRole

DEFAULT_TIME = datetime(2026, 1, 1, 12, 0, 0)


def make_user(
    user_id: int = 1,
    username: str = 'u1',
    role: UserRole = UserRole.user,
) -> SimpleNamespace:
    '''Создаёт фиктивного пользователя.'''
    return SimpleNamespace(
        id=user_id,
        username=username,
        first_name='Иван',
        last_name='Иванов',
        role=role,
        password_hash='hash',
        created_at=DEFAULT_TIME,
    )


def make_category(category_id: int = 10, name: str = 'Категория'):
    '''Создаёт фиктивную категорию.'''
    return SimpleNamespace(
        id=category_id,
        name=name,
        created_at=DEFAULT_TIME,
    )


def make_article(
    article_id: int = 100,
    *,
    status: ArticleStatus = ArticleStatus.published,
    author_id: int = 1,
    author_username: str = 'author',
    category_id: int = 10,
    category_name: str = 'Категория',
) -> SimpleNamespace:
    '''Создаёт фиктивную статью со связями для сериализации.'''
    return SimpleNamespace(
        id=article_id,
        title='Заголовок',
        content='Текст статьи',
        status=status,
        sentiment=Sentiment.neutral,
        age_rating=0,
        category_id=category_id,
        author_id=author_id,
        created_at=DEFAULT_TIME,
        updated_at=DEFAULT_TIME,
        category=make_category(category_id, category_name),
        author=make_user(author_id, author_username),
    )


def make_comment(
    comment_id: int = 200,
    *,
    status: CommentStatus = CommentStatus.approved,
    author_id: int = 1,
    author_username: str = 'commenter',
    article_id: int = 100,
) -> SimpleNamespace:
    '''Создаёт фиктивный комментарий со связью автора.'''
    return SimpleNamespace(
        id=comment_id,
        text='Комментарий',
        article_id=article_id,
        author_id=author_id,
        status=status,
        created_at=DEFAULT_TIME,
        author=make_user(author_id, author_username),
    )


def make_like(
    like_id: int = 300,
    article_id: int = 100,
    user_id: int = 1,
) -> SimpleNamespace:
    '''Создаёт фиктивный лайк.'''
    return SimpleNamespace(
        id=like_id,
        article_id=article_id,
        user_id=user_id,
        created_at=DEFAULT_TIME,
    )


class FakeRepo:
    '''Подмена репозитория: помнит вызовы, методы настраиваются точечно.

    Метод задаётся через :meth:`set` (например, ``repo.set('get', ...)``).
    Ненастроенные методы возвращают ``None``. Вызовы записываются, что
    позволяет проверять аргументы и число обращений к репозиторию.

    Подмены хранятся в словаре конкретного экземпляра, чтобы несколько
    фейков разных тестов не перекрывали друг друга.
    '''

    def __init__(self) -> None:
        '''Готовит список вызовов и словарь точечных подмен.'''
        self.calls: list[tuple[str, tuple, dict]] = []
        object.__setattr__(self, '_overrides', {})

    def set(self, name: str, method) -> None:
        '''Подменяет метод ``name`` на ``method`` для этого экземпляра.

        Служебные методы не подменяются: ``count`` и ``call_args``
        читают историю вызовов напрямую из ``calls``.
        '''
        if name in ('set', 'names', 'call_args', 'count', 'reset'):
            raise ValueError(f'метод {name} является служебным')

        self._overrides[name] = method

    def __getattr__(self, name: str):
        '''Возвращает записывающий вызов-заглушку для ``name``.

        Атрибуты экземпляра (``calls``, ``_overrides``) сюда не
        попадают: Python находит их раньше. Возврат вызывается сразу,
        чтобы асинхронные подмены не превращались в «корутину в
        корутине».
        '''

        def _proxy(*args, **kwargs):
            self.calls.append((name, args, kwargs))
            method = self._overrides.get(name)
            if method is None:
                return None

            return method(*args, **kwargs)

        return _proxy

    def names(self) -> list[str]:
        '''Возвращает имена методов, которые вызывались.'''
        return [name for name, _args, _kwargs in self.calls]

    def call_args(self, name: str):
        '''Возвращает ``(args, kwargs)`` последнего вызова метода.'''
        for method, args, kwargs in reversed(self.calls):
            if method == name:
                return args, kwargs

        raise AssertionError(f'метод {name} не вызывался')

    def count(self, name: str) -> int:
        '''Возвращает число вызовов метода ``name``.'''
        return sum(1 for method, *_ in self.calls if method == name)

    def reset(self) -> None:
        '''Очищает подмены и записанные вызовы.'''
        self._overrides.clear()
        self.calls.clear()


class FakeModeration:
    '''Подмена сервиса модерации: тон и рейтинг фиксированы.'''

    def __init__(
        self,
        sentiment: Sentiment = Sentiment.negative,
        age_rating: int = 18,
    ) -> None:
        '''Запоминает результат, который вернёт ``analyze``.'''
        from app.services.moderation import ModerationResult

        self.result = ModerationResult(
            sentiment=sentiment,
            age_rating=age_rating,
        )

    async def analyze(self, text: str):
        '''Возвращает настроенный результат анализа.'''
        return self.result
