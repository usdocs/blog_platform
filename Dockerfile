# Базовый образ Python
FROM python:3.12-slim

# Отключаем буферизацию вывода и запись .pyc-файлов
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

WORKDIR /app

# Копируем uv из официального образа (быстрый установщик окружений)
COPY --from=ghcr.io/astral-sh/uv:latest /uv /uvx /bin/

# Копируем манифест зависимостей и lock-файл отдельным слоем для кеширования
COPY pyproject.toml uv.lock ./
# Создаём изолированное окружение только с боевыми зависимостями
RUN uv sync --frozen --no-dev

# Делаем исполняемые файлы окружения доступными по PATH
ENV PATH="/app/.venv/bin:$PATH"

# Копируем исходный код проекта
COPY . .

EXPOSE 8000

# Миграции БД выполняются автоматически при старте приложения (см. lifespan)
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
