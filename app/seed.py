'''Заполнение базы данных тестовыми (демонстрационными) данными.

Данные подобраны так, чтобы наглядно показать все возможности сервиса:
пользователей с разными ролями, категории, опубликованные статьи и черновики,
статьи с разной тональностью и возрастными ограничениями, комментарии
в разных статусах модерации и лайки.
'''

import asyncio

from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.enums import ArticleStatus, CommentStatus, Sentiment, UserRole
from app.core.security import hash_password
from app.models.article import Article
from app.models.category import Category
from app.models.comment import Comment
from app.models.like import Like
from app.models.user import User

# (логин, имя, фамилия, пароль, роль)
USERS: tuple[tuple[str, str, str, str, UserRole], ...] = (
    ('admin', 'Админ', 'Админов', 'Admin1!', UserRole.admin),
    ('moderator', 'Модератор', 'Модераторов', 'Moder1!',
     UserRole.moderator),
    ('alice', 'Алиса', 'Иванова', 'Alice1!', UserRole.user),
    ('bob', 'Боб', 'Петров', 'Bob1!', UserRole.user),
)

CATEGORIES: tuple[str, ...] = ('Технологии', 'Наука', 'Спорт', 'Культура')

# (название, контент, категория, автор, статус, тональность, возраст)
ARTICLES: tuple[
    tuple[str, str, str, str, ArticleStatus, Sentiment, int], ...
] = (
    (
        'Добро пожаловать в наш блог',
        'Сегодня прекрасный день! Мы с радостью и любовью открываем '
        'наш блог. Здесь вы найдёте много хорошего и позитивного контента.',
        'Технологии',
        'admin',
        ArticleStatus.published,
        Sentiment.positive,
        0,
    ),
    (
        'Проблемы современного образования',
        'К сожалению, в системе образования всё ещё много проблем: '
        'устаревшие программы и нехватка учителей. Это ужасно и вызывает '
        'разочарование у студентов.',
        'Наука',
        'alice',
        ArticleStatus.published,
        Sentiment.negative,
        0,
    ),
    (
        'Обзор нового смартфона',
        'Смартфон имеет дисплей 6.1 дюйма, камеру на 48 мегапикселей и '
        'батарею на 4000 мАч. Комплект поставки стандартный.',
        'Технологии',
        'bob',
        ArticleStatus.draft,
        Sentiment.neutral,
        0,
    ),
    (
        'Спорт делает нас лучше',
        'Регулярные тренировки отлично влияют на здоровье и настроение. '
        'Это замечательно, я люблю бегать по утрам!',
        'Спорт',
        'alice',
        ArticleStatus.published,
        Sentiment.positive,
        0,
    ),
    (
        'История одного преступления',
        'В детективе описывается кровь и насилие, есть сцены убийства и '
        'оружие. Материал не рекомендуется лицам младше 16 лет.',
        'Культура',
        'bob',
        ArticleStatus.published,
        Sentiment.negative,
        16,
    ),
    (
        'Польза и вред кофе',
        'Кофе содержит кофеин. В умеренных количествах напиток безопасен, '
        'но избыток может вызвать бессонницу.',
        'Наука',
        'admin',
        ArticleStatus.published,
        Sentiment.neutral,
        0,
    ),
)

# (индекс статьи, автор, текст, статус модерации)
COMMENTS: tuple[tuple[int, str, str, CommentStatus], ...] = (
    (0, 'alice', 'Отличная статья, спасибо!', CommentStatus.approved),
    (0, 'bob', 'Полностью согласен с автором.', CommentStatus.approved),
    (1, 'bob', 'Важная тема, жаль что всё так плохо.', CommentStatus.pending),
    (3, 'admin', 'Бег по утрам — лучшее начало дня!', CommentStatus.approved),
    (4, 'alice', 'Слишком мрачно для меня.', CommentStatus.rejected),
)

# (индекс статьи, автор лайка)
LIKES: tuple[tuple[int, str], ...] = (
    (0, 'alice'),
    (0, 'bob'),
    (1, 'admin'),
    (3, 'bob'),
    (3, 'moderator'),
    (5, 'alice'),
)


async def seed_database(
    db: AsyncSession, reset: bool = False
) -> dict[str, int]:
    '''Заполняет базу данных демонстрационными данными.

    Если данные уже существуют и ``reset`` не установлен, ничего не делает —
    это защищает от случайного дублирования при повторном запуске.
    '''
    if reset:
        # Полная очистка таблиц с учётом внешних ключей (CASCADE)
        await db.execute(
            text(
                'TRUNCATE TABLE likes, comments, articles, categories, users '
                'RESTART IDENTITY CASCADE'
            )
        )
        await db.commit()
        # Очищаем identity map сессии: после TRUNCATE объекты, добавленные
        # ранее в эту же сессию, ссылаются на уже удалённые строки. Без
        # expunge_all повторный flush вызвал бы конфликт идентификаторов
        # (SAWarning) или подмену объектов.
        db.expunge_all()

    already_seeded = await db.scalar(select(User).limit(1))

    if already_seeded is not None:
        return {
            'users': 0,
            'categories': 0,
            'articles': 0,
            'comments': 0,
            'likes': 0,
        }

    # Пользователи
    users: dict[str, User] = {}

    for username, first_name, last_name, password, role in USERS:
        user = User(
            username=username,
            first_name=first_name,
            last_name=last_name,
            password_hash=await asyncio.to_thread(hash_password, password),
            role=role,
        )
        db.add(user)
        users[username] = user

    # Категории
    categories: dict[str, Category] = {}

    for name in CATEGORIES:
        category = Category(name=name)
        db.add(category)
        categories[name] = category

    # Статьи (связи задаются через объекты ORM — FK проставляются
    # автоматически)
    articles: list[Article] = []

    for (
        title, content, category_name, author_name, status, sentiment, age
    ) in ARTICLES:
        article = Article(
            title=title,
            content=content,
            category=categories[category_name],
            author=users[author_name],
            status=status,
            sentiment=sentiment,
            age_rating=age,
        )
        db.add(article)
        articles.append(article)

    # Комментарии
    for article_idx, author_name, text_value, comment_status in COMMENTS:
        db.add(
            Comment(
                text=text_value,
                article=articles[article_idx],
                author=users[author_name],
                status=comment_status,
            )
        )

    # Лайки
    for article_idx, author_name in LIKES:
        db.add(Like(article=articles[article_idx], user=users[author_name]))

    await db.commit()

    return {
        'users': len(USERS),
        'categories': len(CATEGORIES),
        'articles': len(ARTICLES),
        'comments': len(COMMENTS),
        'likes': len(LIKES),
    }
