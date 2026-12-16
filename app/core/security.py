'''Безопасность: хеширование паролей и работа с JWT-токенами.

Схема защиты чувствительных данных построена по принципу «соль + перец»:

* **Соль (salt)** — случайное значение, которое Argon2 генерирует
  автоматически для каждого пароля и сохраняет внутри самого хеша.
* **Перец (pepper)** — секретный ключ подписи JWT-токенов
  (``settings.jwt_secret_key``), который применяется в алгоритме
  HMAC-SHA256 (HS256) и хранится в переменной окружения, а не в БД.
'''

from datetime import datetime, timedelta, timezone
from typing import cast
from uuid import uuid4

import jwt
from argon2 import PasswordHasher
from argon2.exceptions import VerifyMismatchError
from fastapi import HTTPException, status

from app.core.config import settings

# Argon2 — рекомендуемый алгоритм хеширования паролей. Соль генерируется
# автоматически при каждом вызове hash() и хранится вместе с хешем.
_password_hasher = PasswordHasher()


def hash_password(password: str) -> str:
    '''Возвращает хеш пароля (Argon2 с автоматической солью).'''
    return cast(str, _password_hasher.hash(password))


def verify_password(password: str, password_hash: str) -> bool:
    '''Проверяет соответствие пароля его хешу.'''
    try:
        return cast(bool, _password_hasher.verify(password_hash, password))

    except VerifyMismatchError:
        return False


def _create_token(
    subject: int | str,
    token_type: str,
    expires_delta: timedelta,
) -> str:
    '''Создаёт подписанный JWT-токен с заданным временем жизни.'''
    now = datetime.now(timezone.utc)
    payload = {
        'sub': str(subject),
        'type': token_type,
        'iss': settings.jwt_issuer,
        'aud': settings.jwt_audience,
        'iat': now,
        'exp': now + expires_delta,
        # Уникальный идентификатор токена (JWT ID). Поля ``iat`` и ``exp``
        # имеют секундную точность, поэтому два токена, выданные в одну и ту
        # же секунду, были бы идентичны. ``jti`` гарантирует уникальность
        # каждого выпущенного токена, что важно при ротации (обновлении).
        'jti': str(uuid4()),
    }
    # HS256 = HMAC-SHA256: токен подписывается «перцем» (секретным ключом).
    return jwt.encode(
        payload,
        settings.jwt_secret_key,
        algorithm=settings.jwt_algorithm,
    )


def create_access_token(user_id: int) -> str:
    '''Создаёт короткоживущий access-токен.'''
    return _create_token(
        user_id,
        'access',
        timedelta(minutes=settings.access_token_expire_minutes),
    )


def create_refresh_token(user_id: int) -> str:
    '''Создаёт долгоживущий refresh-токен.'''
    return _create_token(
        user_id,
        'refresh',
        timedelta(days=settings.refresh_token_expire_days),
    )


def decode_token(token: str, expected_type: str) -> dict[str, object]:
    '''Декодирует и проверяет JWT-токен, возвращает его payload.

    Проверяются подпись, срок действия, издатель, аудитория и тип токена.
    '''
    try:
        payload = cast(
            dict[str, object],
            jwt.decode(
                token,
                settings.jwt_secret_key,
                algorithms=[settings.jwt_algorithm],
                issuer=settings.jwt_issuer,
                audience=settings.jwt_audience,
            ),
        )

    except jwt.PyJWTError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail='Недействительный или просроченный токен',
        ) from exc

    if payload.get('type') != expected_type:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail='Неверный тип токена',
        )

    return payload
