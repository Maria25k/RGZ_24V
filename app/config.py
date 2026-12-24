"""Настройки подключения к БД из переменных окружения."""

import os

from sqlalchemy.engine import URL


def database_url() -> str | URL:
    """DATABASE_URL, если задан, иначе URL из переменных POSTGRES_*."""
    explicit = os.getenv("DATABASE_URL")
    if explicit:
        return explicit
    password = os.getenv("POSTGRES_PASSWORD")
    if not password:
        raise RuntimeError("Переменная окружения POSTGRES_PASSWORD не задана")
    return URL.create(
        "postgresql+psycopg",
        username=os.getenv("POSTGRES_USER", "vacation"),
        password=password,
        host=os.getenv("POSTGRES_HOST", "db"),
        port=int(os.getenv("POSTGRES_PORT", "5432")),
        database=os.getenv("POSTGRES_DB", "vacation"),
    )
