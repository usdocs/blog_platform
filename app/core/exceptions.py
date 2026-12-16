'''Доменные исключения бизнес-логики.

Сервисный слой не знает про HTTP: он поднимает доменные исключения,
а перевод в статус-код и тело ответа выполняет слой представления
(обработчики в ``app.api.exceptions``). Это позволяет использовать
бизнес-логику вне веб-контекста (CLI, фоновые задачи) без FastAPI.
'''


class DomainError(Exception):
    '''Базовое доменное исключение.

    Все исключения бизнес-логики наследуются от него, чтобы их можно
    было обрабатывать общим способом на границе HTTP.
    '''

    def __init__(self, message: str) -> None:
        '''Сохраняет текст ошибки, который вернётся клиенту.'''
        super().__init__(message)
        self.message = message


class AuthenticationError(DomainError):
    '''Неверные учётные данные, пароль или токен.'''


class PermissionDeniedError(DomainError):
    '''Недостаточно прав для выполнения операции.'''


class NotFoundError(DomainError):
    '''Запрошенный объект не найден.'''


class ConflictError(DomainError):
    '''Конфликт состояния: дубликат, непустая категория и т. п.'''


class BadRequestError(DomainError):
    '''Некорректные входные данные бизнес-операции.'''


class ServiceUnavailableError(DomainError):
    '''Внешний сервис (ИИ-модель) не настроен или недоступен.'''


class BadGatewayError(DomainError):
    '''Внешний сервис вернул некорректный ответ.'''


class DatabaseError(DomainError):
    '''Ошибка обращения к базе данных (недоступна, таймаут и т. п.).'''
