'''Перевод доменных исключений в HTTP-ответы.

Слой представления (эндпоинты) ловит доменные исключения в ``except
DomainError`` и формирует из них HTTP-ответ через ``to_http_exception``.
Здесь хранится соответствие доменных исключений статус-кодам HTTP и
запасной обработчик непредвиденных ошибок (500).
'''

import logging

from fastapi import FastAPI, HTTPException, Request, status
from fastapi.responses import JSONResponse

from app.core.exceptions import (
    AuthenticationError,
    BadGatewayError,
    BadRequestError,
    ConflictError,
    DatabaseError,
    DomainError,
    NotFoundError,
    PermissionDeniedError,
    ServiceUnavailableError,
)

logger = logging.getLogger(__name__)

# Соответствие доменных исключений кодам HTTP, которые увидит клиент.
_STATUS_CODES: dict[type[Exception], int] = {
    AuthenticationError: status.HTTP_401_UNAUTHORIZED,
    PermissionDeniedError: status.HTTP_403_FORBIDDEN,
    NotFoundError: status.HTTP_404_NOT_FOUND,
    ConflictError: status.HTTP_409_CONFLICT,
    BadRequestError: status.HTTP_400_BAD_REQUEST,
    ServiceUnavailableError: status.HTTP_503_SERVICE_UNAVAILABLE,
    BadGatewayError: status.HTTP_502_BAD_GATEWAY,
    DatabaseError: status.HTTP_503_SERVICE_UNAVAILABLE,
}


def to_http_exception(exc: DomainError) -> HTTPException:
    '''Логирует доменное исключение и формирует из него ``HTTPException``.

    Эндпоинты вызывают эту функцию из ``except DomainError`` и пробрасывают
    результат: статус-код берётся из ``_STATUS_CODES``, а текст ошибки —
    из сообщения исключения.
    '''
    status_code = _STATUS_CODES.get(
        type(exc), status.HTTP_500_INTERNAL_SERVER_ERROR
    )
    logger.error('%s -> %d: %s', exc.__class__.__name__, status_code, exc)
    return HTTPException(status_code=status_code, detail=str(exc))


async def handle_unexpected_exception(
    request: Request, exc: Exception
) -> JSONResponse:
    '''Обрабатывает непредвиденные исключения как 500.

    Доменные исключения ловятся в эндпоинтах, поэтому сюда попадают только
    неожиданные сбои: баги, необработанные ошибки — они логируются с
    трассировкой, а клиенту возвращается общий ответ без внутренних деталей.
    '''
    logger.exception(
        'Непредвиденная ошибка при обработке %s %s',
        request.method,
        request.url.path,
    )
    return JSONResponse(
        status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
        content={'detail': 'Внутренняя ошибка сервера'},
    )


def register_exception_handlers(app: FastAPI) -> None:
    '''Регистрирует запасной обработчик непредвиденных исключений.'''
    app.add_exception_handler(Exception, handle_unexpected_exception)
