from pydantic_settings import BaseSettings, SettingsConfigDict

class Settings(BaseSettings):
    APP_NAME: str = "University Assets Service (async)"
    DATABASE_URL: str = "sqlite+aiosqlite:///./app.db"  # async для приложения
    DB_SYNC_URL: str | None = None                      # sync для Alembic
    DEBUG: bool = True

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="forbid",
    )

settings = Settings()
