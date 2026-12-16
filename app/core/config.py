'''Настройки приложения.

Все параметры читаются из переменных окружения и файла ``.env``
с помощью библиотеки ``pydantic-settings``.
'''

from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    '''Конфигурация сервиса.

    Значения переменных окружения имеют приоритет над значениями из ``.env``.
    '''

    model_config = SettingsConfigDict(
        env_file='.env',
        env_file_encoding='utf-8',
        case_sensitive=False,
        extra='ignore',
    )

    # --- Общие настройки приложения ---
    project_name: str = 'Платформа для блогов'
    api_v1_prefix: str = '/api/v1'
    debug: bool = False

    # --- Настройки подключения к PostgreSQL ---
    postgres_user: str = 'blog'
    postgres_password: str = 'blog'
    postgres_host: str = 'localhost'
    postgres_port: int = 5432
    postgres_db: str = 'blog'

    # --- Настройки JWT-аутентификации ---
    # «Перец» (pepper) — секретный ключ подписи JWT-токенов.
    # Используется алгоритм HMAC-SHA256 (HS256), то есть ключ выступает
    # в роли перца для HMAC-подписи. В продакшене задаётся только через
    # переменную окружения JWT_SECRET_KEY. Ключ должен быть не короче 32 байт.
    jwt_secret_key: str = 'super-secret-key-change-me-in-production-please'
    jwt_algorithm: str = 'HS256'
    jwt_issuer: str = 'blog-platform'
    jwt_audience: str = 'blog-platform-api'
    # Короткий срок (15 минут) ограничивает ущерб при утечке access-токена.
    access_token_expire_minutes: int = 15
    # Refresh-токен живёт 7 дней — сессию продлеваем без повторного входа.
    refresh_token_expire_days: int = 7

    # --- Настройки внешней LLM-модели (OpenAI-совместимый API) ---
    # По умолчанию используется GigaChat (Сбер): бесплатный доступ для
    # физических лиц. GigaChat авторизуется через OAuth — из ключа авторизации
    # получается временный access-токен (см. ``llm_auth_mode`` и
    # ``llm_oauth_token_url``). Можно подключить любой OpenAI-совместимый
    # провайдер (OpenRouter, Qwen, Groq, DeepSeek, Gemini), поменяв
    # ``llm_base_url``, ``llm_model`` и поставив ``llm_auth_mode='bearer'``.
    # Если ``llm_api_key`` не задан, ИИ-анализ недоступен: сервис модерации
    # возвращает ошибку 503 (встроенного запасного алгоритма нет).
    llm_base_url: str = 'https://api.giga.chat/v1'
    llm_api_key: str | None = None
    llm_model: str = 'GigaChat-2'
    # Режим авторизации: 'oauth' — GigaChat (ключ -> access-токен),
    # 'bearer' — обычный API-ключ (OpenRouter, Qwen, Groq и т.п.).
    llm_auth_mode: str = 'oauth'
    llm_oauth_token_url: str = (
        'https://ngw.devices.sberbank.ru:9443/api/v2/oauth'
    )
    llm_oauth_scope: str = 'GIGACHAT_API_PERS'
    # Проверка SSL-сертификата при обращении к внешней LLM. У GigaChat
    # сертификат выпущен НУЦ Минцифры и в ряде окружений не проходит проверку;
    # тогда можно установить ``LLM_VERIFY_SSL=false``.
    llm_verify_ssl: bool = True

    @property
    def database_url(self) -> str:
        '''Строка подключения к БД для асинхронного драйвера ``asyncpg``.'''
        return (
            f'postgresql+asyncpg://{self.postgres_user}'
            f':{self.postgres_password}'
            f'@{self.postgres_host}:{self.postgres_port}'
            f'/{self.postgres_db}'
        )


@lru_cache
def get_settings() -> Settings:
    '''Возвращает закешированный экземпляр настроек.'''
    return Settings()


settings = get_settings()
