'''Общие схемы: типы полей, пагинация и базовые модели.'''

from typing import Annotated, Generic, TypeVar

from pydantic import BaseModel
from pydantic.types import StringConstraints

T = TypeVar('T')


def check_password_strength(value: str) -> str:
    '''Проверяет сложность пароля и возвращает его без изменений.

    Требования: хотя бы одна заглавная и одна строчная буква (любого
    алфавита), один спецсимвол (не буква, цифра, подчёркивание и не
    пробел) и одна цифра; пробелы запрещены. Длина задаётся ``Field``
    на схеме. Все нарушения собираются в одно сообщение, чтобы клиент
    увидел полный список требований за одну попытку.
    '''
    problems: list[str] = []

    if not any(c.isupper() for c in value):
        problems.append('нужна хотя бы одна заглавная буква')

    if not any(c.islower() for c in value):
        problems.append('нужна хотя бы одна строчная буква')

    if any(c.isspace() for c in value):
        problems.append('пароль не может содержать пробелы')

    if not any(not (c.isalnum() or c.isspace()) for c in value):
        problems.append(
            'нужен хотя бы один спецсимвол (не буква, цифра, '
            'подчёркивание или пробел)'
        )

    if not any(c.isdigit() for c in value):
        problems.append('нужна хотя бы одна цифра')

    if problems:
        raise ValueError('; '.join(problems))

    return value


# Текст без ведущих и завершающих пробелов, не пустой (стрип применяется
# раньше min_length, поэтому строка из пробелов отвергается как пустая).
StrippedStr = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1)
]


class Page(BaseModel, Generic[T]):
    '''Страница пагинированного ответа.'''

    items: list[T]
    total: int
    page: int
    size: int
    pages: int
