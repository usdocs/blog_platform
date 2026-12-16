'''Датаклассы передачи данных между слоями приложения.

Именуются по тем же атрибутам, что и ORM-модели: это позволяет передать
собранный объект в слой доступа к данным целиком, без перечисления
полей, и собрать модель через ``Model(**asdict(data))``.
'''

from dataclasses import dataclass

from app.core.enums import ArticleStatus, Sentiment
from app.models.category import Category
from app.models.user import User
from app.schemas.article import ArticleCreate
from app.services.moderation import ModerationService


@dataclass(slots=True)
class NewArticle:
    '''Данные новой статьи: поля запроса и результат модерации.'''

    title: str
    content: str
    category_id: int
    author_id: int
    status: ArticleStatus
    sentiment: Sentiment
    age_rating: int

    @classmethod
    async def from_model(
        cls,
        data: ArticleCreate,
        category: Category,
        author: User,
        moderation: ModerationService,
    ) -> 'NewArticle':
        '''Собирает данные статьи, вычислив модерацию контента.

        Тональность и возрастное ограничение берутся из сервиса
        модерации, поэтому объект всегда создаётся с заполненными
        полями — клиент не может задать их самостоятельно.
        '''
        result = await moderation.analyze(data.content)

        return cls(
            title=data.title,
            content=data.content,
            category_id=category.id,
            author_id=author.id,
            status=data.status,
            sentiment=result.sentiment,
            age_rating=result.age_rating,
        )
