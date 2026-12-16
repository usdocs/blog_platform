'''Сервис модерации контента (ИИ-функция проекта).

На основе содержания статьи определяет:

* **тональность** (позитивная / нейтральная / негативная);
* **возрастное ограничение** (0+, 6+, 12+, 16+, 18+).

Анализ выполняется **только** внешней LLM-моделью через
OpenAI-совместимый API (по умолчанию GigaChat от Сбера с
OAuth-авторизацией). Модель за один запрос возвращает обе характеристики
в формате JSON. Если ключ не задан или внешний сервис недоступен,
возвращается ошибка — встроенного запасного алгоритма нет.
'''

import json
import time
import uuid
from functools import cache
from typing import cast

import httpx
from pydantic import BaseModel

from app.core.config import settings
from app.core.enums import Sentiment
from app.core.exceptions import BadGatewayError, ServiceUnavailableError

# Словарь соответствия меток внешней модели нашим перечислениям.
# Ключи — в верхнем регистре, потому что разные модели возвращают метки
# в разном регистре (POSITIVE, Positive, positive).
_SENTIMENT_LABELS: dict[str, Sentiment] = {
    'POSITIVE': Sentiment.positive,
    'NEUTRAL': Sentiment.neutral,
    'NEGATIVE': Sentiment.negative,
}

# Допустимые значения возрастного рейтинга, которые может вернуть модель:
# 0 (без ограничений) и метки 6+, 12+, 16+, 18+.
_VALID_AGE_RATINGS: frozenset[int] = frozenset({0, 6, 12, 16, 18})

# Системный промпт для внешней LLM. Требуем строгий JSON, чтобы ответ было
# просто распарсить. Слово «JSON» присутствует в промпте — это обязательное
# условие режима ``json_object`` у OpenAI-совместимых провайдеров.
_LLM_SYSTEM_PROMPT = (
    'Ты — модератор блога. Определи по тексту две характеристики и верни '
    'строго один JSON-объект без пояснений и без текста вне него, '
    'обязательно с обоими полями: '
    '{"sentiment": "positive|neutral|negative", "age_rating": 0|6|12|16|18}. '
    'sentiment — эмоциональная тональность текста. '
    'age_rating — минимальный допустимый возраст: 0 — без ограничений, '
    '6 — мистика/страшное, 12 — оружие/драки, 16 — насилие/кровь/алкоголь, '
    '18 — наркотики/секс/азартные игры. '
    'Если текста мало или признаков нет, всё равно верни оба поля со '
    'значениями по умолчанию: '
    '{"sentiment": "neutral", "age_rating": 0}.'
)

# --- Параметры обращения к внешней LLM (не магические числа в коде) ---
# Сетевой таймаут HTTP-запросов к модели и к OAuth-сервису (в секундах).
_LLM_TIMEOUT_SECONDS = 30.0
# Ограничение длины ответа модели в токенах. JSON с тональностью и возрастом
# занимает меньше 50 токенов, 150 — с запасом на пояснения модели.
_LLM_MAX_TOKENS = 150
# Температура 0 делает ответ детерминированным: задача классификации, где
# одна и та же статья должна получать одну и ту же пару значений.
_LLM_TEMPERATURE = 0.0
# За сколько секунд до истечения access-токена запрашивать новый, чтобы не
# использовать уже почти протухший токен в «приграничных» запросах.
_TOKEN_REFRESH_MARGIN_SECONDS = 60
# Стандартное время жизни access-токена GigaChat — 30 минут (1800 секунд).
# Используется, если сервис авторизации не вернул поле ``expires_at``.
_TOKEN_DEFAULT_LIFETIME_SECONDS = 1800


class ModerationResult(BaseModel):
    '''Результат анализа содержания статьи.'''

    sentiment: Sentiment
    age_rating: int


def _normalize_sentiment(label: object) -> Sentiment:
    '''Преобразует метку модели в перечисление ``Sentiment``.

    Неизвестная метка трактуется как нейтральная — безопасное значение
    по умолчанию, чтобы не «сломать» статью из-за капризов модели.
    '''
    return _SENTIMENT_LABELS.get(str(label).upper(), Sentiment.neutral)


def _normalize_age_rating(value: object) -> int:
    '''Приводит возраст из ответа модели к допустимому значению.

    Вне набора {0, 6, 12, 16, 18} и нечисловые значения (в том числе
    отсутствующее поле) дают 0 — «без ограничений»: при пустом объекте
    модели это единственное безопасное значение, которое не выставляет
    статье произвольный возрастной ценз.
    '''
    try:
        # ``value`` — неструктурированные данные из JSON-ответа модели
        # (число или строка); ``int`` на этапе выполнения корректен.
        rating = int(value)  # type: ignore[call-overload]

    except (TypeError, ValueError):
        return 0

    return rating if rating in _VALID_AGE_RATINGS else 0


def _extract_json(text: str) -> dict[str, object]:
    '''Извлекает JSON-объект из ответа модели.

    Модель может обернуть JSON в markdown-блок (`````json ... ``` ``) или
    добавить пояснения. Функция вырезает первый ``{...}`` и парсит его;
    отсутствие объекта — ошибка ответа, которую вызывающий код переводит
    в ``BadGatewayError``.
    '''
    stripped = text.strip()
    # Снимаем markdown-обёртку, если модель вернула код-блок.
    if stripped.startswith('```'):
        stripped = stripped.strip('`').strip()
        if stripped.lower().startswith('json'):
            # Отрезаем префикс 'json' (4 символа) после ```json.
            stripped = stripped[4:].strip()

    start = stripped.find('{')

    end = stripped.rfind('}')
    if start == -1 or end == -1 or end <= start:
        raise ValueError('В ответе модели нет JSON-объекта')

    # Срез от первой `{` до последней `}` — это всегда JSON-объект, поэтому
    # ``json.loads`` здесь возвращает словарь (либо бросает ``ValueError``).
    return cast(dict[str, object], json.loads(stripped[start:end + 1]))


class ModerationService:
    '''Сервис анализа тональности и возрастных ограничений контента.'''

    def __init__(self) -> None:
        '''Инициализирует кеш access-токена для OAuth-авторизации.'''
        self._access_token: str | None = None
        self._token_expires_at: float = 0.0

    async def analyze(self, text: str) -> ModerationResult:
        '''Анализирует текст внешней LLM-моделью.

        Встроенного запасного алгоритма нет: если ключ не задан, метод
        поднимает ``ServiceUnavailableError``, а при недоступности модели
        или некорректном ответе — ``BadGatewayError``. Слой представления
        отображает их как 503 и 502 соответственно.
        '''
        if not settings.llm_api_key:
            raise ServiceUnavailableError(
                'ИИ-модель не настроена: задайте LLM_API_KEY'
            )

        try:
            return await self._analyze_via_llm(text)

        except (
            httpx.HTTPError,
            IndexError,
            KeyError,
            ValueError,
            TypeError,
        ) as exc:
            raise BadGatewayError(
                'ИИ-модель недоступна или вернула некорректный ответ'
            ) from exc

    async def _obtain_access_token(self) -> str:
        '''Получает (и кеширует) access-токен GigaChat через OAuth.

        Токен действует около 30 минут, поэтому обращаемся к сервису
        авторизации только когда кешированный токен близок к истечению.
        '''
        token = self._access_token
        if (
            token is not None
            and self._token_expires_at > time.time()
            + _TOKEN_REFRESH_MARGIN_SECONDS
        ):
            return token

        headers = {
            # Ключ авторизации GigaChat передаётся как есть после ``Basic ``.
            'Authorization': f'Basic {settings.llm_api_key}',
            'RqUID': str(uuid.uuid4()),
            'Content-Type': 'application/x-www-form-urlencoded',
            'Accept': 'application/json',
        }

        async with httpx.AsyncClient(
            timeout=_LLM_TIMEOUT_SECONDS, verify=settings.llm_verify_ssl,
        ) as client:
            response = await client.post(
                settings.llm_oauth_token_url,
                headers=headers,
                data={'scope': settings.llm_oauth_scope},
            )
            response.raise_for_status()
            payload = response.json()

        # ``access_token`` гарантированно строка; явное приведение уточняет
        # тип (``payload`` имеет тип ``Any``) и убирает возврат ``str | None``.
        token = str(payload['access_token'])

        self._access_token = token
        # ``expires_at`` — unix-время; если его нет, считаем токен валидным
        # стандартные 30 минут (значение по умолчанию).
        self._token_expires_at = float(
            payload.get(
                'expires_at', time.time() + _TOKEN_DEFAULT_LIFETIME_SECONDS
            )
        )
        return token

    async def _analyze_via_llm(self, text: str) -> ModerationResult:
        '''Запрашивает тональность и возраст у внешней LLM (JSON-ответ).'''
        url = f'{settings.llm_base_url.rstrip("/")}/chat/completions'
        if settings.llm_auth_mode == 'oauth':
            token = await self._obtain_access_token()

        else:
            # ``analyze`` вызывает метод только при заданном ключе, поэтому
            # ``cast`` безопасен и нужен лишь для корректности типов (mypy).
            token = cast(str, settings.llm_api_key)

        headers = {
            'Authorization': f'Bearer {token}',
            'Content-Type': 'application/json',
        }
        # ``response_format`` намеренно не используется: OpenAI-совместимый
        # режим GigaChat/Qwen (и ряда других провайдеров) его не поддерживает.
        # Вместо этого жёстко требуем JSON в промпте, а ``_extract_json``
        # надёжно извлекает объект даже из ответа с пояснениями или
        # markdown-обёрткой.
        payload = {
            'model': settings.llm_model,
            'messages': [
                {'role': 'system', 'content': _LLM_SYSTEM_PROMPT},
                {'role': 'user', 'content': text},
            ],
            'max_tokens': _LLM_MAX_TOKENS,
            'temperature': _LLM_TEMPERATURE,
        }

        async with httpx.AsyncClient(
            timeout=_LLM_TIMEOUT_SECONDS, verify=settings.llm_verify_ssl,
        ) as client:
            response = await client.post(url, headers=headers, json=payload)
            response.raise_for_status()
            data = response.json()

        content = data['choices'][0]['message']['content']

        parsed = _extract_json(content)

        return ModerationResult(
            sentiment=_normalize_sentiment(parsed.get('sentiment')),
            age_rating=_normalize_age_rating(parsed.get('age_rating')),
        )


@cache
def get_moderation_service() -> ModerationService:
    '''Возвращает единственный экземпляр сервиса модерации.

    Экземпляр кешируется самой функцией: он единственный на процесс,
    поэтому кеш OAuth-токена внутри сервиса переживает множество
    запросов. Выделено в отдельную функцию, чтобы в тестах её можно было
    подменить через ``app.dependency_overrides``.
    '''
    return ModerationService()
