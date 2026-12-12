from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    host: str = "127.0.0.1"
    port: int = 8000
    data_dir: str = "./.clipforge-data"
    database_url: str = "sqlite:///./.clipforge-data/clipforge.db"
    max_upload_mb: int = 2048

    model_config = SettingsConfigDict(env_file=".env", extra="ignore", case_sensitive=False)


settings = Settings()
