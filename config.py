from pydantic_settings import BaseSettings, SettingsConfigDict


class Config(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    telegram_token: str
    allowed_user_id: int
    gemini_api_key: str

    database_url: str = "sqlite+aiosqlite:///data/geodude.db"
    photos_dir: str = "data/photos"
    persistence_file: str = "data/ptb_persistence"

    webhook_url: str = ""
    health_webhook_secret: str = ""
    health_webhook_port: int = 8080

    llm_provider: str = "gemini"
    llm_model: str = "gemini-2.5-flash"
    log_level: str = "INFO"

    @property
    def sync_database_url(self) -> str:
        return self.database_url.replace("sqlite+aiosqlite://", "sqlite://")


config = Config()
