"""
MongoDB client for trading data.
Keeps trading data (orders, positions, watchlist) in MongoDB.
"""

from motor.motor_asyncio import AsyncIOMotorClient, AsyncIOMotorDatabase

from app.core.config import settings

# MongoDB client
_client: AsyncIOMotorClient = None
_db: AsyncIOMotorDatabase = None


def get_mongodb_client() -> AsyncIOMotorClient:
    """Get MongoDB client instance."""
    global _client
    if _client is None:
        _client = AsyncIOMotorClient(settings.mongo_url)
    return _client


def get_database() -> AsyncIOMotorDatabase:
    """Get MongoDB database instance."""
    global _db
    if _db is None:
        client = get_mongodb_client()
        _db = client[settings.db_name]
    return _db


async def close_mongodb_connection():
    """Close MongoDB connection on shutdown."""
    global _client
    if _client is not None:
        _client.close()
        _client = None


# Convenience function for direct import
db = get_database()
