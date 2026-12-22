from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """App settings, read from the .env file in the backend folder."""

    model_config = SettingsConfigDict(env_file=".env")

    database_url: str
    frontend_origin: str = "http://localhost:5173"
    facility_time_zone: str = "America/Puerto_Rico"  # FR-25


settings = Settings()
