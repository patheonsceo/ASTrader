"""
Supabase client initialization.
Provides both sync and async clients for different use cases.
"""

from functools import lru_cache

from supabase import Client, create_client
from supabase.lib.client_options import ClientOptions

from app.core.config import settings


@lru_cache
def get_supabase_client() -> Client:
    """
    Get cached Supabase client for regular operations.

    Uses the service_role key for backend operations,
    which bypasses RLS for admin tasks.
    """
    return create_client(
        settings.supabase_url,
        settings.supabase_service_role_key,
        options=ClientOptions(
            auto_refresh_token=False,
            persist_session=False,
        )
    )


@lru_cache
def get_supabase_anon_client() -> Client:
    """
    Get cached Supabase client with anon key.

    Use this for operations that should respect RLS policies.
    """
    return create_client(
        settings.supabase_url,
        settings.supabase_anon_key,
        options=ClientOptions(
            auto_refresh_token=False,
            persist_session=False,
        )
    )


# Convenience instances for direct import
supabase = get_supabase_client()
supabase_anon = get_supabase_anon_client()
