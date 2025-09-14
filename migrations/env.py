# migrations/env.py
from logging.config import fileConfig
from sqlalchemy import engine_from_config, pool
from alembic import context
from app.db.sessions import Base  # где объявлен Base
from app.core.config import settings
from app.models.models import *
config = context.config
if config.config_file_name is not None:
    fileConfig(config.config_file_name)

target_metadata = Base.metadata

# IMPORTANT: подставляем URL динамически из Settings
config.set_main_option(
    "sqlalchemy.url",
    getattr(settings, "DB_SYNC_URL", None) or getattr(settings, "DATABASE_URL")
)

def run_migrations_online() -> None:
    connectable = engine_from_config(
        config.get_section(config.config_ini_section),
        prefix="sqlalchemy.",
        poolclass=pool.NullPool,
        future=True,
    )
    with connectable.connect() as connection:
        context.configure(
            connection=connection,
            target_metadata=target_metadata,
            compare_type=True,   # следить за изменениями типов
            compare_server_default=True,
        )
        with context.begin_transaction():
            context.run_migrations()

run_migrations_online()
