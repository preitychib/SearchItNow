from pydantic import Field, computed_field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    es_url: str = Field(default="http://localhost:9200", alias="ES_URL")
    qdrant_url: str = Field(default="http://localhost:6333", alias="QDRANT_URL")
    postgres_dsn: str = Field(
        default="postgresql://postgres:postgres@localhost:5432/searchdb",
        alias="POSTGRES_DSN",
    )
    redis_url: str = Field(default="redis://localhost:6379/0", alias="REDIS_URL")

    @computed_field  # type: ignore[prop-decorator]
    @property
    def database_url(self) -> str:
        """SQLAlchemy async URL derived from POSTGRES_DSN."""
        return self.postgres_dsn.replace("postgresql://", "postgresql+asyncpg://", 1)


settings = Settings()
