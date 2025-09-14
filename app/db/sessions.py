# app/db/sessions.py
from __future__ import annotations

from typing import AsyncGenerator

from sqlalchemy.ext.asyncio import (
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)
from sqlalchemy.orm import DeclarativeBase

from app.core.config import settings


# === База декларативных моделей ===
class Base(DeclarativeBase):
    pass


# === Движок ===
# Важно: для Postgres URL должен быть в async-формате, например:
# postgresql+asyncpg://user:pass@host:5432/dbname
engine = create_async_engine(
    settings.DATABASE_URL,
    echo=getattr(settings, "DEBUG", False),
    future=True,
)

# === Фабрика сессий ===
# Имя именно async_session_maker — чтобы совпадало с импортами в проекте
async_session_maker = async_sessionmaker(
    bind=engine,
    class_=AsyncSession,
    expire_on_commit=False,
)

# (Если хочешь сохранить старое имя — делаем алиас)
AsyncSessionLocal = async_session_maker


# === Зависимость для FastAPI ===
async def get_async_session() -> AsyncGenerator[AsyncSession, None]:
    async with async_session_maker() as session:
        yield session


# === Инициализация схемы (создаёт только отсутствующие таблицы) ===
async def init_db() -> None:
    """Создаём таблицы (если их нет). Не заменяет миграции!"""
    async with engine.begin() as conn:
        # импорт здесь, чтобы избежать циклических импортов
        from app.models.models import Building, Room, Equipment  # noqa: F401
        # и другие модели, если они не подтягиваются через импорт пакета
        await conn.run_sync(Base.metadata.create_all)


# Опционально: корректно закрыть engine на выключении приложения
async def dispose_engine() -> None:
    await engine.dispose()


__all__ = [
    "Base",
    "engine",
    "async_session_maker",
    "AsyncSessionLocal",
    "get_async_session",
    "init_db",
    "dispose_engine",
]
