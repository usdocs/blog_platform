'''Тесты модуля безопасности: хеширование паролей и JWT-токены.'''

from datetime import timedelta

import jwt
import pytest
from fastapi import HTTPException

from app.core.config import settings
from app.core.security import (
    create_access_token,
    create_refresh_token,
    decode_token,
    hash_password,
    verify_password,
)


class TestPasswordHashing:
    '''Тесты хеширования паролей (Argon2 с автоматической солью).'''

    def test_hash_is_not_plain_password(self):
        '''Хеш не совпадает с исходным паролем.'''
        hashed = hash_password('secret-password')
        assert hashed != 'secret-password'
        # Формат хеша Argon2
        assert hashed.startswith('$argon2')

    def test_hash_is_unique_due_to_salt(self):
        '''Каждый вызов даёт новый хеш благодаря случайной соли.'''
        first = hash_password('secret-password')
        second = hash_password('secret-password')
        assert first != second

    def test_verify_correct_password(self):
        '''Правильный пароль проходит проверку.'''
        hashed = hash_password('secret-password')
        assert verify_password('secret-password', hashed) is True

    def test_verify_wrong_password(self):
        '''Неправильный пароль отклоняется.'''
        hashed = hash_password('secret-password')
        assert verify_password('wrong-password', hashed) is False


class TestJwtTokens:
    '''Тесты создания и декодирования JWT-токенов.'''

    def test_access_token_has_expected_type(self):
        '''Access-токен содержит type='access'.'''
        token = create_access_token(42)
        payload = jwt.decode(
            token,
            settings.jwt_secret_key,
            algorithms=[settings.jwt_algorithm],
            audience=settings.jwt_audience,
            issuer=settings.jwt_issuer,
        )
        assert payload['sub'] == '42'
        assert payload['type'] == 'access'

    def test_refresh_token_has_expected_type(self):
        '''Refresh-токен содержит type='refresh'.'''
        token = create_refresh_token(42)
        payload = jwt.decode(
            token,
            settings.jwt_secret_key,
            algorithms=[settings.jwt_algorithm],
            audience=settings.jwt_audience,
            issuer=settings.jwt_issuer,
        )
        assert payload['type'] == 'refresh'

    def test_decode_token_returns_payload(self):
        '''decode_token возвращает payload корректного токена.'''
        token = create_access_token(7)
        payload = decode_token(token, 'access')
        assert payload['sub'] == '7'

    def test_decode_token_wrong_type_raises_401(self):
        '''Токен неверного типа отклоняется.'''
        token = create_refresh_token(7)
        with pytest.raises(HTTPException) as exc_info:
            decode_token(token, 'access')
        assert exc_info.value.status_code == 401

    def test_decode_token_invalid_raises_401(self):
        '''Испорченный токен отклоняется.'''
        with pytest.raises(HTTPException) as exc_info:
            decode_token('not-a-valid-token', 'access')
        assert exc_info.value.status_code == 401

    def test_decode_token_wrong_secret_raises_401(self):
        '''Токен, подписанный другим ключом, отклоняется.'''
        now = __import__('datetime').datetime.now(
            __import__('datetime').timezone.utc
        )
        forged = jwt.encode(
            {'sub': '1', 'type': 'access', 'exp': now + timedelta(minutes=5)},
            'another-secret-key-long-enough-for-hs256',  # чужой ключ
            algorithm='HS256',
        )
        with pytest.raises(HTTPException):
            decode_token(forged, 'access')
