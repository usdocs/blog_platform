'''Агрегация всех роутеров API.

Роутеры объединены в один ``api_router``, чтобы в ``app.main`` подключать
их одной строкой. Разбиение на модули по сущностям (auth, users, ...)
делает структуру логичной и упрощает навигацию по коду.
'''

from fastapi import APIRouter

from app.api.v1.endpoints import (
    articles,
    auth,
    categories,
    comments,
    likes,
    users,
)

api_router = APIRouter()
api_router.include_router(auth.router)
api_router.include_router(users.router)
api_router.include_router(categories.router)
api_router.include_router(articles.router)
api_router.include_router(comments.router)
api_router.include_router(likes.router)
