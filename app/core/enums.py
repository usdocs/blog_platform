'''Общие перечисления (Enum), используемые моделями и схемами.'''

from enum import Enum


class UserRole(str, Enum):
    '''Уровень прав пользователя.'''

    user = 'user'            # обычный пользователь
    moderator = 'moderator'  # модератор комментариев
    admin = 'admin'          # администратор


class ArticleStatus(str, Enum):
    '''Статус статьи: черновик или опубликована.'''

    draft = 'draft'
    published = 'published'


class CommentStatus(str, Enum):
    '''Статус модерации комментария.'''

    pending = 'pending'    # ожидает модерации
    approved = 'approved'  # одобрен
    rejected = 'rejected'  # отклонён


class Sentiment(str, Enum):
    '''Тональность (характер) содержания статьи.'''

    positive = 'positive'
    neutral = 'neutral'
    negative = 'negative'


class AgeRating(int, Enum):
    '''Возрастное ограничение (минимальный допустимый возраст).'''

    zero = 0          # 0+  — без ограничений
    six = 6           # 6+
    twelve = 12       # 12+
    sixteen = 16      # 16+
    eighteen = 18     # 18+
