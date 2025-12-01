"""
ASTrade Backend API - Main Application Entry Point

This is the Supabase-based API with real-time market data from AngelOne.

Run with:
    uvicorn app.main:app --reload

For production:
    uvicorn app.main:app --host 0.0.0.0 --port 8000
"""

import asyncio
import logging
import signal
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.core.config import settings
from app.core.mongodb import close_mongodb_connection

# Import routers
from app.routers import (
    admin_router,
    auth_router,
    deposits_router,
    market_router,
    orders_router,
    payments_router,
    positions_router,
    users_router,
    watchlist_router,
)
from app.routers.websocket import router as websocket_router

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)


# =============================================================================
# Application Lifespan
# =============================================================================

@asynccontextmanager
async def lifespan(app: FastAPI):
    """
    Application lifespan handler.
    
    Startup:
    - Initialize AngelOne WebSocket connection
    - Start trading engine
    - Connect to market data
    
    Shutdown:
    - Close WebSocket connections
    - Stop trading engine
    - Close database connections
    """
    logger.info("Starting ASTrade API...")
    
    # Start background services
    angelone_task = None
    try:
        # Import here to avoid circular imports
        from app.core.angelone import get_angelone_client, close_angelone_client
        from app.core.angelone_websocket import get_angelone_websocket, close_angelone_websocket
        from app.core.websocket_server import get_market_data_manager
        from app.core.trading_engine import start_trading_engine, stop_trading_engine
        
        # Check if AngelOne is configured
        angelone_configured = bool(
            getattr(settings, 'angelone_api_key', None) and
            getattr(settings, 'angelone_client_id', None)
        )
        
        if angelone_configured:
            try:
                # Initialize AngelOne client
                client = get_angelone_client()
                await client.login()
                logger.info("AngelOne authentication successful")
                
                # Start WebSocket for market data
                ws = get_angelone_websocket()
                market_data_manager = get_market_data_manager()
                
                # Register callback for market data
                ws.on_tick = market_data_manager.on_tick_received
                
                # Connect and subscribe
                if await ws.connect():
                    # Subscribe to MCX instruments
                    await ws.subscribe([
                        "MCX:GOLD",
                        "MCX:SILVER",
                        "MCX:CRUDEOIL",
                        "MCX:NATURALGAS",
                        "MCX:COPPER"
                    ])
                    
                    # Start WebSocket receive loop in background
                    angelone_task = asyncio.create_task(ws.run())
                    logger.info("AngelOne WebSocket connected and subscribed")
                
            except Exception as e:
                logger.warning(f"AngelOne initialization failed: {e}")
                logger.info("Running without live market data - using simulated prices")
        else:
            logger.info("AngelOne not configured - using simulated market data")
        
        # Start trading engine
        await start_trading_engine()
        logger.info("Trading engine started")
        
        yield
        
    finally:
        # Shutdown
        logger.info("Shutting down ASTrade API...")
        
        # Cancel AngelOne task
        if angelone_task:
            angelone_task.cancel()
            try:
                await angelone_task
            except asyncio.CancelledError:
                pass
        
        # Stop trading engine
        try:
            from app.core.trading_engine import stop_trading_engine
            await stop_trading_engine()
        except Exception as e:
            logger.error(f"Error stopping trading engine: {e}")
        
        # Close AngelOne connections
        try:
            from app.core.angelone_websocket import close_angelone_websocket
            from app.core.angelone import close_angelone_client
            await close_angelone_websocket()
            await close_angelone_client()
        except Exception as e:
            logger.error(f"Error closing AngelOne connections: {e}")
        
        # Close MongoDB connection
        await close_mongodb_connection()
        logger.info("Shutdown complete")


# =============================================================================
# Create FastAPI Application
# =============================================================================

app = FastAPI(
    title="ASTrade API",
    description="""
Trading simulation platform API with real-time market data.

## Features

- **Real-time Market Data**: Live prices from AngelOne SmartAPI
- **Simulated Trading**: Trade with points (deposited INR equivalent)
- **WebSocket Updates**: Real-time ticks and P&L updates
- **Position Management**: Long/short positions with SL/TP
- **Deposit System**: Manual deposit approval workflow

## Authentication

All protected endpoints require a Bearer token:
```
Authorization: Bearer <access_token>
```

## WebSocket Endpoints

- `/api/ws` - Market data and general updates
- `/api/ws/trading` - Trading-specific updates (authenticated)

## Note

This is a SIMULATION platform. No real trading occurs.
All trades are executed using points that represent deposited INR.
    """,
    version="2.1.0",
    docs_url="/docs",
    redoc_url="/redoc",
    lifespan=lifespan
)


# =============================================================================
# CORS Middleware
# =============================================================================

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# =============================================================================
# Include Routers
# =============================================================================

# Auth & User Management (Supabase)
app.include_router(auth_router, prefix="/api")
app.include_router(users_router, prefix="/api")
app.include_router(deposits_router, prefix="/api")
app.include_router(admin_router, prefix="/api")
app.include_router(payments_router, prefix="/api")

# Trading (MongoDB)
app.include_router(watchlist_router, prefix="/api")
app.include_router(market_router, prefix="/api")
app.include_router(orders_router, prefix="/api")
app.include_router(positions_router, prefix="/api")

# WebSocket
app.include_router(websocket_router, prefix="/api")


# =============================================================================
# Health Endpoints
# =============================================================================

@app.get("/")
async def root():
    """Health check endpoint."""
    return {
        "status": "healthy",
        "service": "ASTrade API",
        "version": "2.1.0",
        "mode": "simulation"
    }


@app.get("/health")
async def health_check():
    """Detailed health check endpoint."""
    from app.core.websocket_server import get_connection_manager
    
    connection_manager = get_connection_manager()
    
    return {
        "status": "healthy",
        "services": {
            "auth_database": "supabase",
            "trading_database": "mongodb",
            "market_data": "angelone" if getattr(settings, 'angelone_api_key', None) else "simulated"
        },
        "websocket": {
            "connections": connection_manager.get_connection_count(),
            "authenticated_users": connection_manager.get_user_count()
        }
    }


@app.get("/api/info")
async def api_info():
    """API information endpoint."""
    return {
        "name": "ASTrade Trading Simulation API",
        "version": "2.1.0",
        "description": "Paper trading platform with real market data",
        "endpoints": {
            "auth": "/api/auth/*",
            "users": "/api/users/*",
            "deposits": "/api/deposits/*",
            "trading": {
                "market": "/api/market/*",
                "orders": "/api/orders/*",
                "positions": "/api/positions/*",
                "watchlist": "/api/watchlist/*"
            },
            "websocket": {
                "market_data": "/api/ws",
                "trading": "/api/ws/trading"
            },
            "admin": "/api/admin/*"
        }
    }


# For backwards compatibility
api = app
