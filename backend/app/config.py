from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """
    All configuration is loaded from environment variables (or .env file).
    Pydantic validates types and raises clear errors if anything is missing.
    """

    # Anthropic — used for extraction (classify + extract nodes) and skill generation
    anthropic_api_key: str

    # Voyage AI — used for generating embeddings (semantic search)
    # Free tier at https://dash.voyageai.com — no credit card needed
    voyage_api_key: str

    # GitHub personal access token — needed for private repos, recommended
    # even for public repos to avoid the 60 req/hour unauthenticated limit
    github_token: str = ""

    # Async postgres connection string
    database_url: str = "postgresql+asyncpg://brain:brain@localhost:5432/company_brain"

    # Claude model for extraction — haiku is the cheapest, good enough for classify/extract
    extraction_model: str = "claude-haiku-4-5-20251001"

    # Voyage embedding model — voyage-3-lite is cheapest, outputs 512-dim vectors
    embedding_model: str = "voyage-3-lite"

    app_env: str = "development"

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")


# Single shared instance — import this everywhere
settings = Settings()
