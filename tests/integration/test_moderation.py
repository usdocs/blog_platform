'''Тесты сервиса модерации: нормализация ответа и путь через LLM.'''

import json
import time

import httpx
import pytest

from app.core.config import settings
from app.core.enums import Sentiment
from app.core.exceptions import BadGatewayError, ServiceUnavailableError
from app.services.moderation import (
    ModerationResult,
    ModerationService,
    _extract_json,
    _normalize_age_rating,
    _normalize_sentiment,
    get_moderation_service,
)


@pytest.fixture
def service():
    '''Возвращает сервис модерации (изолированный от глобального синглтона).'''
    return ModerationService()


class TestNormalizers:
    '''Тесты вспомогательных функций приведения ответа модели.'''

    def test_normalize_sentiment_known(self):
        '''Известные метки (в любом регистре) приводятся к перечислению.'''
        assert _normalize_sentiment('positive') == Sentiment.positive
        assert _normalize_sentiment('NEUTRAL') == Sentiment.neutral
        assert _normalize_sentiment('Negative') == Sentiment.negative

    def test_normalize_sentiment_unknown(self):
        '''Неизвестная метка — нейтральная.'''
        assert _normalize_sentiment('странно') == Sentiment.neutral
        assert _normalize_sentiment(None) == Sentiment.neutral

    def test_normalize_age_rating_valid(self):
        '''Допустимые значения возвращаются как есть.'''
        assert _normalize_age_rating(0) == 0
        assert _normalize_age_rating(16) == 16
        assert _normalize_age_rating('18') == 18

    def test_normalize_age_rating_invalid(self):
        '''Недопустимые или нечисловые значения дают 0 без ограничений.'''
        assert _normalize_age_rating(3) == 0
        assert _normalize_age_rating(21) == 0
        assert _normalize_age_rating('много') == 0
        assert _normalize_age_rating(None) == 0

    def test_extract_json_plain(self):
        '''Чистый JSON-объект парсится напрямую.'''
        assert _extract_json('{"sentiment": "positive"}') == {
            'sentiment': 'positive',
        }

    def test_extract_json_markdown(self):
        '''JSON, обёрнутый в markdown-блок, извлекается.'''
        text = '```json\n{"sentiment": "negative", "age_rating": 16}\n```'
        assert _extract_json(text) == {
            'sentiment': 'negative',
            'age_rating': 16,
        }

    def test_extract_json_with_extra_text(self):
        '''JSON с пояснениями вокруг извлекается.'''
        text = 'Вот результат: {"sentiment": "neutral"} Надеюсь, помог.'
        assert _extract_json(text) == {'sentiment': 'neutral'}

    def test_extract_json_no_json_raises(self):
        '''Ответ без JSON-объекта вызывает ошибку.'''
        with pytest.raises(ValueError):
            _extract_json('здесь нет объекта')

    def test_extract_json_array_without_object_raises(self):
        '''Ответ-массив без JSON-объекта ({...}) вызывает ошибку.'''
        with pytest.raises(ValueError):
            _extract_json('[1, 2, 3]')


class TestAnalyze:
    '''Тесты комплексного анализа текста (только через внешнюю LLM).'''

    async def test_analyze_without_key_raises_unavailable(self, service):
        '''Без ключа внешняя модель недоступна — доменное исключение.'''
        with pytest.raises(ServiceUnavailableError):
            await service.analyze('любой текст')

    async def test_analyze_with_key_uses_llm(self, service, monkeypatch):
        '''При заданном ключе результат берётся у внешней LLM.'''
        monkeypatch.setattr(settings, 'llm_api_key', 'fake-key')

        async def fake_llm(text):
            return ModerationResult(
                sentiment=Sentiment.positive, age_rating=16,
            )

        monkeypatch.setattr(service, '_analyze_via_llm', fake_llm)

        result = await service.analyze('текст')
        assert result.sentiment == Sentiment.positive
        assert result.age_rating == 16

    async def test_analyze_llm_error_raises_bad_gateway(
        self, service, monkeypatch
    ):
        '''Ошибка внешней LLM приводит к доменному исключению шлюза.'''
        monkeypatch.setattr(settings, 'llm_api_key', 'fake-key')

        async def fake_llm(text):
            raise httpx.HTTPError('внешний сервис недоступен')

        monkeypatch.setattr(service, '_analyze_via_llm', fake_llm)

        with pytest.raises(BadGatewayError):
            await service.analyze('любой текст')


class TestLlmBearerPath:
    '''Тесты пути через внешнюю LLM в режиме ``bearer`` (обычный API-ключ).'''

    async def test_analyze_via_llm(self, service, monkeypatch):
        '''Корректный JSON-ответ модели даёт обе характеристики.'''
        monkeypatch.setattr(settings, 'llm_api_key', 'fake-key')
        monkeypatch.setattr(settings, 'llm_auth_mode', 'bearer')
        captured = {}

        class FakeResponse:
            def raise_for_status(self):
                return None

            def json(self):
                return {
                    'choices': [{
                        'message': {
                            'content': json.dumps(
                                {'sentiment': 'positive', 'age_rating': 16},
                            ),
                        },
                    }],
                }

        class FakeClient:

            def __init__(self, **kwargs):
                captured['timeout'] = kwargs.get('timeout')

            async def __aenter__(self):
                return self

            async def __aexit__(self, *args):
                return None

            async def post(self, *args, **kwargs):
                captured['url'] = args[0]
                captured['headers'] = kwargs.get('headers')
                captured['payload'] = kwargs.get('json')
                return FakeResponse()

        monkeypatch.setattr(httpx, 'AsyncClient', FakeClient)

        result = await service._analyze_via_llm('хороший текст')

        assert result.sentiment == Sentiment.positive
        assert result.age_rating == 16
        assert captured['url'] == f'{settings.llm_base_url}/chat/completions'
        assert captured['headers']['Authorization'] == 'Bearer fake-key'
        assert captured['payload']['model'] == settings.llm_model

    async def test_analyze_via_llm_markdown_response(
        self, service, monkeypatch
    ):
        '''JSON в markdown-обёртке корректно распознаётся.'''
        monkeypatch.setattr(settings, 'llm_api_key', 'fake-key')
        monkeypatch.setattr(settings, 'llm_auth_mode', 'bearer')

        class FakeResponse:
            def raise_for_status(self):
                return None

            def json(self):
                content = (
                    '```json\n'
                    '{"sentiment": "negative", "age_rating": 12}\n'
                    '```'
                )
                return {'choices': [{'message': {'content': content}}]}

        class FakeClient:

            def __init__(self, **kwargs):
                pass

            async def __aenter__(self):
                return self

            async def __aexit__(self, *args):
                return None

            async def post(self, *args, **kwargs):
                return FakeResponse()

        monkeypatch.setattr(httpx, 'AsyncClient', FakeClient)

        result = await service._analyze_via_llm('текст')
        assert result.sentiment == Sentiment.negative
        assert result.age_rating == 12

    async def test_analyze_via_llm_invalid_age_falls_back_to_zero(
        self, service, monkeypatch
    ):
        '''Вне набора возраст получает 0: ценз модели не выставляется.'''
        monkeypatch.setattr(settings, 'llm_api_key', 'fake-key')
        monkeypatch.setattr(settings, 'llm_auth_mode', 'bearer')

        class FakeResponse:
            def raise_for_status(self):
                return None

            def json(self):
                return {
                    'choices': [{
                        'message': {
                            'content': json.dumps(
                                {'sentiment': 'neutral', 'age_rating': 99},
                            ),
                        },
                    }],
                }

        class FakeClient:

            def __init__(self, **kwargs):
                pass

            async def __aenter__(self):
                return self

            async def __aexit__(self, *args):
                return None

            async def post(self, *args, **kwargs):
                return FakeResponse()

        monkeypatch.setattr(httpx, 'AsyncClient', FakeClient)

        result = await service._analyze_via_llm('сцена с кровью')
        assert result.sentiment == Sentiment.neutral
        assert result.age_rating == 0

    async def test_analyze_via_llm_empty_object_is_neutral(
        self, service, monkeypatch
    ):
        '''Пустой JSON-объект читается как «нейтрально, без ограничений».

        Так модель отвечает на короткие тексты без признаков: статья не
        должна падать с 502 из-за неполного ответа.
        '''
        monkeypatch.setattr(settings, 'llm_api_key', 'fake-key')
        monkeypatch.setattr(settings, 'llm_auth_mode', 'bearer')

        class FakeResponse:
            def raise_for_status(self):
                return None

            def json(self):
                return {
                    'choices': [{
                        'message': {'content': '```json\n{}\n```'},
                    }],
                }

        class FakeClient:

            def __init__(self, **kwargs):
                pass

            async def __aenter__(self):
                return self

            async def __aexit__(self, *args):
                return None

            async def post(self, *args, **kwargs):
                return FakeResponse()

        monkeypatch.setattr(httpx, 'AsyncClient', FakeClient)

        result = await service._analyze_via_llm('Текст без признаков.')
        assert result.sentiment == Sentiment.neutral
        assert result.age_rating == 0

    async def test_analyze_via_llm_unknown_sentiment_is_neutral(
        self, service, monkeypatch,
    ):
        '''Неизвестная метка тональности трактуется как нейтральная.'''
        monkeypatch.setattr(settings, 'llm_api_key', 'fake-key')
        monkeypatch.setattr(settings, 'llm_auth_mode', 'bearer')

        class FakeResponse:
            def raise_for_status(self):
                return None

            def json(self):
                return {
                    'choices': [{
                        'message': {
                            'content': json.dumps(
                                {'sentiment': 'восторг', 'age_rating': 0},
                            ),
                        },
                    }],
                }

        class FakeClient:

            def __init__(self, **kwargs):
                pass

            async def __aenter__(self):
                return self

            async def __aexit__(self, *args):
                return None

            async def post(self, *args, **kwargs):
                return FakeResponse()

        monkeypatch.setattr(httpx, 'AsyncClient', FakeClient)

        result = await service._analyze_via_llm('текст')
        assert result.sentiment == Sentiment.neutral


class TestGigaChatOAuth:
    '''Тесты OAuth-авторизации GigaChat (обмен ключа на access-токен).'''

    async def test_obtain_access_token(self, service, monkeypatch):
        '''OAuth-запрос возвращает токен и передаёт ключ в заголовке Basic.'''
        monkeypatch.setattr(settings, 'llm_api_key', 'auth-key')
        captured = {}

        class FakeResponse:
            def raise_for_status(self):
                return None

            def json(self):
                return {
                    'access_token': 'token-123',
                    'expires_at': 2_000_000_000,
                }

        class FakeClient:

            def __init__(self, **kwargs):
                captured['verify'] = kwargs.get('verify')

            async def __aenter__(self):
                return self

            async def __aexit__(self, *args):
                return None

            async def post(self, *args, **kwargs):
                captured['url'] = args[0]
                captured['headers'] = kwargs.get('headers')
                captured['data'] = kwargs.get('data')
                return FakeResponse()

        monkeypatch.setattr(httpx, 'AsyncClient', FakeClient)

        token = await service._obtain_access_token()

        assert token == 'token-123'
        assert captured['url'] == settings.llm_oauth_token_url
        assert captured['headers']['Authorization'] == 'Basic auth-key'
        assert captured['data']['scope'] == settings.llm_oauth_scope

    async def test_obtain_access_token_cached(self, service, monkeypatch):
        '''Второй вызов в течение срока действия использует кеш.'''
        monkeypatch.setattr(settings, 'llm_api_key', 'auth-key')
        calls = []

        class FakeResponse:
            def raise_for_status(self):
                return None

            def json(self):
                return {
                    'access_token': 'token-123',
                    'expires_at': time.time() + 1800,
                }

        class FakeClient:

            def __init__(self, **kwargs):
                pass

            async def __aenter__(self):
                return self

            async def __aexit__(self, *args):
                return None

            async def post(self, *args, **kwargs):
                calls.append(args[0])
                return FakeResponse()

        monkeypatch.setattr(httpx, 'AsyncClient', FakeClient)

        assert await service._obtain_access_token() == 'token-123'
        assert await service._obtain_access_token() == 'token-123'
        assert len(calls) == 1

    async def test_analyze_via_llm_oauth_uses_access_token(
        self, service, monkeypatch,
    ):
        '''В режиме oauth чат-запрос подписывается access-токеном.'''
        monkeypatch.setattr(settings, 'llm_api_key', 'auth-key')
        monkeypatch.setattr(settings, 'llm_auth_mode', 'oauth')
        captured = {}

        async def fake_token():
            return 'access-token-xyz'

        monkeypatch.setattr(service, '_obtain_access_token', fake_token)

        class FakeResponse:
            def raise_for_status(self):
                return None

            def json(self):
                return {
                    'choices': [{
                        'message': {
                            'content': json.dumps(
                                {'sentiment': 'positive', 'age_rating': 0},
                            ),
                        },
                    }],
                }

        class FakeClient:

            def __init__(self, **kwargs):
                pass

            async def __aenter__(self):
                return self

            async def __aexit__(self, *args):
                return None

            async def post(self, *args, **kwargs):
                captured['headers'] = kwargs.get('headers')
                return FakeResponse()

        monkeypatch.setattr(httpx, 'AsyncClient', FakeClient)

        result = await service._analyze_via_llm('текст')

        assert result.sentiment == Sentiment.positive
        assert (
            captured['headers']['Authorization'] == 'Bearer access-token-xyz'
        )


class TestSingleton:
    '''Тесты получения сервиса модерации.'''

    def test_get_moderation_service_returns_same_instance(self):
        '''Функция возвращает один и тот же экземпляр (синглтон).'''
        assert get_moderation_service() is get_moderation_service()
