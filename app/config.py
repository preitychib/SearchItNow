from typing import Optional

from pydantic import Field, computed_field
from pydantic_settings import BaseSettings, SettingsConfigDict

from app.eval.corpus_profile import (
    CorpusProfile,
    golden_path_for_profile,
    index_limit_for_profile,
)

# INDEX_LIMIT unset (-1) → derive from CORPUS_PROFILE. Use 0 to force full corpus.
_INDEX_LIMIT_SENTINEL = -1


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    es_url: str = Field(default="http://localhost:9200", alias="ES_URL")
    qdrant_url: str = Field(default="http://localhost:6333", alias="QDRANT_URL")
    postgres_dsn: str = Field(
        default="postgresql://postgres:postgres@localhost:5432/searchdb",
        alias="POSTGRES_DSN",
    )
    redis_url: str = Field(default="redis://localhost:6379/0", alias="REDIS_URL")

    corpus_profile: CorpusProfile = Field(default="local_5k", alias="CORPUS_PROFILE")
    index_limit: int = Field(default=_INDEX_LIMIT_SENTINEL, alias="INDEX_LIMIT")

    @computed_field  # type: ignore[prop-decorator]
    @property
    def effective_index_limit(self) -> Optional[int]:
        """Row cap for load_data; None indexes the full cleaned CSV."""
        if self.index_limit == _INDEX_LIMIT_SENTINEL:
            return index_limit_for_profile(self.corpus_profile)
        if self.index_limit <= 0:
            return None
        return self.index_limit

    @computed_field  # type: ignore[prop-decorator]
    @property
    def eval_golden_path(self) -> str:
        """Golden JSON file aligned with the active corpus profile."""
        return str(golden_path_for_profile(self.corpus_profile))

    @computed_field  # type: ignore[prop-decorator]
    @property
    def database_url(self) -> str:
        """SQLAlchemy async URL derived from POSTGRES_DSN."""
        return self.postgres_dsn.replace("postgresql://", "postgresql+asyncpg://", 1)


settings = Settings()
