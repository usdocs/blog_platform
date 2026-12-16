'''Настройка логирования приложения.

Логи пишутся в стандартный поток вывода (stdout), откуда их собирают
uvicorn и docker. Уровень определяется настройкой ``debug``: DEBUG в
режиме отладки, иначе INFO.
'''

import logging

from app.core.config import settings

# Формат записи: время, уровень, имя логгера, сообщение.
_LOG_FORMAT = '%(asctime)s %(levelname)s [%(name)s] %(message)s'


def configure_logging() -> None:
    '''Настраивает корневой логгер приложения.

    Вызывается один раз при старте, до создания экземпляра ``FastAPI``.
    Если логгер уже настроен (например, pytest-плагином), повторная
    настройка пропускается, чтобы не создавать дублирующиеся обработчики.
    '''
    level = logging.DEBUG if settings.debug else logging.INFO
    root = logging.getLogger()
    root.setLevel(level)
    if root.handlers:
        return

    handler = logging.StreamHandler()

    handler.setFormatter(logging.Formatter(_LOG_FORMAT))
    root.addHandler(handler)
