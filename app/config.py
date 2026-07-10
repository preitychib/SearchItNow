from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    es_url: str = Field(default="http://localhost:9200", alias="ES_URL")
    qdrant_url: str = Field(default="http://localhost:6333", alias="QDRANT_URL")
    postgres_dsn: str = Field(default="postgresql://admin:admin@localhost:5432/searchdb", alias="POSTGRES_DSN")
    redis_url: str = Field(default="redis://localhost:6379/0", alias="REDIS_URL")
    # New: for sqlalchemy
    database_url: str = Field(default="postgresql+asyncpg://admin:admin@localhost:5432/searchdb")


settings = Settings()
