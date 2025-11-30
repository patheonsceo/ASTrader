"""
Application configuration using Pydantic Settings.
Loads environment variables with validation.
"""

from functools import lru_cache
from typing import List

from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    """Application settings loaded from environment variables."""

    # Supabase Configuration
    supabase_url: str
    supabase_anon_key: str
    supabase_service_role_key: str
    supabase_jwt_secret: str

    # Database (Optional direct PostgreSQL connection)
    database_url: str | None = None

    # Legacy MongoDB (for trading data)
    mongo_url: str = "mongodb://localhost:27017"
    db_name: str = "astrade"

    # Application Settings
    cors_origins: str = "http://localhost:3000"
    host: str = "0.0.0.0"
    port: int = 8000
    debug: bool = False

    # Legacy Admin Auth (will be replaced by Supabase roles)
    admin_username: str = "owner"
    admin_password: str = "owner123"
    jwt_secret_key: str = "your-secret-key-change-in-production"

    @property
    def cors_origins_list(self) -> List[str]:
        """Parse CORS origins into a list."""
        return [origin.strip() for origin in self.cors_origins.split(",")]

    class Config:
        env_file = ".env"
        env_file_encoding = "utf-8"
        case_sensitive = False


@lru_cache
def get_settings() -> Settings:
    """
    Get cached settings instance.

    Uses lru_cache to ensure settings are only loaded once.
    """
    return Settings()


# Convenience instance for direct import
settings = get_settings()
