from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """App settings, read from the .env file in the backend folder."""

    model_config = SettingsConfigDict(env_file=".env")

    database_url: str
    frontend_origin: str = "http://localhost:5173"
    facility_time_zone: str = "America/Puerto_Rico"  # FR-25
    # Signs login tokens. Each computer uses its own random value; never commit it.
    jwt_secret: str = Field(min_length=32)


settings = Settings()
