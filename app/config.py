from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    app_env: str = "development"
    app_host: str = "127.0.0.1"
    app_port: int = 8000

    workflow_mode: str = "adk_cli"  # or "deterministic"

    agents_cli_path: str = "agents-cli"
    agents_cli_timeout_seconds: int = 25

    mcp_enabled: bool = False
    mcp_server_url: str | None = None
    mcp_timeout_seconds: int = 5

    max_itinerary_days: int = 5

    gemini_api_key: str | None = None

    database_url: str = "sqlite:///./data.db"

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
    )


settings = Settings()
