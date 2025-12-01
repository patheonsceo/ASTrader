"""
Application configuration using Pydantic Settings.
Loads environment variables with validation.
"""

from functools import lru_cache
from typing import List, Optional

from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    """Application settings loaded from environment variables."""

    # ==========================================================================
    # Supabase Configuration
    # ==========================================================================
    supabase_url: str
    supabase_anon_key: str
    supabase_service_role_key: str
    supabase_jwt_secret: str

    # ==========================================================================
    # Database
    # ==========================================================================
    # Optional direct PostgreSQL connection
    database_url: Optional[str] = None

    # MongoDB for trading data
    mongo_url: str = "mongodb://localhost:27017"
    db_name: str = "astrade"

    # ==========================================================================
    # AngelOne SmartAPI Configuration
    # ==========================================================================
    # These are optional - if not set, simulated market data will be used
    angelone_api_key: Optional[str] = None
    angelone_client_id: Optional[str] = None
    angelone_password: Optional[str] = None
    angelone_totp_secret: Optional[str] = None
    
    # AngelOne API endpoints (usually don't need to change)
    angelone_base_url: str = "https://apiconnect.angelbroking.com"
    angelone_ws_url: str = "wss://smartapisocket.angelone.in/smart-stream"

    # ==========================================================================
    # Application Settings
    # ==========================================================================
    cors_origins: str = "http://localhost:3000"
    host: str = "0.0.0.0"
    port: int = 8000
    debug: bool = False
    
    # Environment
    environment: str = "development"  # development, staging, production

    # ==========================================================================
    # Trading Configuration
    # ==========================================================================
    # Default margin requirements (can be overridden per instrument)
    default_intraday_margin: float = 0.20  # 20%
    default_carryforward_margin: float = 0.50  # 50%
    
    # Auto-square off intraday positions (minutes before market close)
    intraday_cutoff_minutes: int = 5
    
    # Maximum allowed positions per user (0 = unlimited)
    max_positions_per_user: int = 0
    
    # Maximum order value per trade
    max_order_value: float = 10000000.0  # 1 Crore

    # ==========================================================================
    # Legacy Admin Auth (for backwards compatibility)
    # ==========================================================================
    admin_username: str = "owner"
    admin_password: str = "owner123"
    jwt_secret_key: str = "your-secret-key-change-in-production"

    # ==========================================================================
    # Computed Properties
    # ==========================================================================
    
    @property
    def cors_origins_list(self) -> List[str]:
        """Parse CORS origins into a list."""
        return [origin.strip() for origin in self.cors_origins.split(",")]
    
    @property
    def is_angelone_configured(self) -> bool:
        """Check if AngelOne is properly configured."""
        return bool(
            self.angelone_api_key and
            self.angelone_client_id and
            self.angelone_password and
            self.angelone_totp_secret
        )

    class Config:
        env_file = ".env"
        env_file_encoding = "utf-8"
        case_sensitive = False
        extra = "ignore"  # Ignore extra fields in .env


@lru_cache
def get_settings() -> Settings:
    """
    Get cached settings instance.

    Uses lru_cache to ensure settings are only loaded once.
    """
    return Settings()


# Convenience instance for direct import
settings = get_settings()
