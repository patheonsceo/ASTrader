# Core module - configuration, auth, database clients, and trading engine

from app.core.config import settings, get_settings
from app.core.auth import (
    get_current_user,
    get_current_active_user,
    get_admin_user,
    get_optional_user,
    verify_token,
)
from app.core.supabase import supabase, supabase_anon
from app.core.mongodb import get_database, db

__all__ = [
    # Config
    "settings",
    "get_settings",
    # Auth
    "get_current_user",
    "get_current_active_user",
    "get_admin_user",
    "get_optional_user",
    "verify_token",
    # Supabase
    "supabase",
    "supabase_anon",
    # MongoDB
    "get_database",
    "db",
]
