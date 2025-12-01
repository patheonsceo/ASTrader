"""
AngelOne SmartAPI Integration Module.

This module handles:
1. Authentication with AngelOne SmartAPI
2. WebSocket connection for live market data
3. REST API calls for historical data
4. Token management and refresh

Documentation: https://smartapi.angelbroking.com/docs
"""

import asyncio
import hashlib
import json
import logging
import time
from datetime import datetime, timedelta
from typing import Any, Callable, Dict, List, Optional

import aiohttp
from pydantic import BaseModel

from app.core.config import settings

logger = logging.getLogger(__name__)


# =============================================================================
# Configuration
# =============================================================================

class AngelOneConfig(BaseModel):
    """AngelOne API Configuration."""
    api_key: str
    client_id: str
    password: str
    totp_secret: str  # For generating TOTP
    
    # API Endpoints
    base_url: str = "https://apiconnect.angelbroking.com"
    ws_url: str = "wss://smartapisocket.angelone.in/smart-stream"
    
    # Endpoints
    login_endpoint: str = "/rest/auth/angelbroking/user/v1/loginByPassword"
    logout_endpoint: str = "/rest/secure/angelbroking/user/v1/logout"
    token_refresh_endpoint: str = "/rest/auth/angelbroking/jwt/v1/generateTokens"
    profile_endpoint: str = "/rest/secure/angelbroking/user/v1/getProfile"
    
    # Market Data Endpoints
    ltp_endpoint: str = "/rest/secure/angelbroking/market/v1/quote/"
    candle_endpoint: str = "/rest/secure/angelbroking/historical/v1/getCandleData"
    
    class Config:
        env_prefix = "ANGELONE_"


# =============================================================================
# Token Manager
# =============================================================================

class TokenManager:
    """Manages AngelOne authentication tokens."""
    
    def __init__(self):
        self.jwt_token: Optional[str] = None
        self.refresh_token: Optional[str] = None
        self.feed_token: Optional[str] = None
        self.token_expiry: Optional[datetime] = None
        self._lock = asyncio.Lock()
    
    def is_token_valid(self) -> bool:
        """Check if current token is valid."""
        if not self.jwt_token or not self.token_expiry:
            return False
        # Consider token invalid 5 minutes before expiry
        return datetime.now() < self.token_expiry - timedelta(minutes=5)
    
    def set_tokens(
        self,
        jwt_token: str,
        refresh_token: str,
        feed_token: str,
        expires_in: int = 86400
    ):
        """Set authentication tokens."""
        self.jwt_token = jwt_token
        self.refresh_token = refresh_token
        self.feed_token = feed_token
        self.token_expiry = datetime.now() + timedelta(seconds=expires_in)
    
    def clear_tokens(self):
        """Clear all tokens."""
        self.jwt_token = None
        self.refresh_token = None
        self.feed_token = None
        self.token_expiry = None


# Global token manager
token_manager = TokenManager()


# =============================================================================
# TOTP Generator (for 2FA)
# =============================================================================

def generate_totp(secret: str) -> str:
    """
    Generate TOTP for AngelOne 2FA.
    Uses pyotp library if available, otherwise manual implementation.
    """
    try:
        import pyotp
        totp = pyotp.TOTP(secret)
        return totp.now()
    except ImportError:
        # Manual TOTP implementation
        import hmac
        import struct
        import base64
        
        # Decode the secret
        key = base64.b32decode(secret.upper() + '=' * (8 - len(secret) % 8))
        
        # Get current time step
        counter = int(time.time()) // 30
        
        # Pack counter as big-endian 8-byte integer
        counter_bytes = struct.pack('>Q', counter)
        
        # Generate HMAC-SHA1
        hmac_result = hmac.new(key, counter_bytes, hashlib.sha1).digest()
        
        # Dynamic truncation
        offset = hmac_result[-1] & 0x0F
        code = struct.unpack('>I', hmac_result[offset:offset + 4])[0]
        code = (code & 0x7FFFFFFF) % 1000000
        
        return str(code).zfill(6)


# =============================================================================
# AngelOne REST API Client
# =============================================================================

class AngelOneClient:
    """
    AngelOne SmartAPI REST Client.
    
    Handles authentication, market data requests, and order management.
    """
    
    def __init__(self, config: Optional[AngelOneConfig] = None):
        """Initialize the client with configuration."""
        self.config = config or self._load_config()
        self._session: Optional[aiohttp.ClientSession] = None
    
    def _load_config(self) -> AngelOneConfig:
        """Load configuration from settings."""
        return AngelOneConfig(
            api_key=getattr(settings, 'angelone_api_key', ''),
            client_id=getattr(settings, 'angelone_client_id', ''),
            password=getattr(settings, 'angelone_password', ''),
            totp_secret=getattr(settings, 'angelone_totp_secret', ''),
        )
    
    async def _get_session(self) -> aiohttp.ClientSession:
        """Get or create HTTP session."""
        if self._session is None or self._session.closed:
            self._session = aiohttp.ClientSession(
                headers={
                    "Content-Type": "application/json",
                    "Accept": "application/json",
                    "X-UserType": "USER",
                    "X-SourceID": "WEB",
                    "X-ClientLocalIP": "127.0.0.1",
                    "X-ClientPublicIP": "127.0.0.1",
                    "X-MACAddress": "00:00:00:00:00:00",
                    "X-PrivateKey": self.config.api_key,
                }
            )
        return self._session
    
    async def close(self):
        """Close the HTTP session."""
        if self._session and not self._session.closed:
            await self._session.close()
    
    async def _make_request(
        self,
        method: str,
        endpoint: str,
        data: Optional[Dict] = None,
        authenticated: bool = True
    ) -> Dict[str, Any]:
        """Make HTTP request to AngelOne API."""
        session = await self._get_session()
        url = f"{self.config.base_url}{endpoint}"
        
        headers = {}
        if authenticated and token_manager.jwt_token:
            headers["Authorization"] = f"Bearer {token_manager.jwt_token}"
        
        try:
            async with session.request(
                method,
                url,
                json=data,
                headers=headers
            ) as response:
                result = await response.json()
                
                if response.status != 200:
                    logger.error(f"API Error: {response.status} - {result}")
                    raise Exception(f"API Error: {result.get('message', 'Unknown error')}")
                
                return result
        except aiohttp.ClientError as e:
            logger.error(f"Request failed: {e}")
            raise
    
    # -------------------------------------------------------------------------
    # Authentication
    # -------------------------------------------------------------------------
    
    async def login(self) -> Dict[str, Any]:
        """
        Login to AngelOne and get authentication tokens.
        
        Returns:
            Dict with jwt_token, refresh_token, and feed_token
        """
        totp = generate_totp(self.config.totp_secret)
        
        data = {
            "clientcode": self.config.client_id,
            "password": self.config.password,
            "totp": totp
        }
        
        result = await self._make_request(
            "POST",
            self.config.login_endpoint,
            data,
            authenticated=False
        )
        
        if result.get("status") and result.get("data"):
            token_data = result["data"]
            token_manager.set_tokens(
                jwt_token=token_data["jwtToken"],
                refresh_token=token_data["refreshToken"],
                feed_token=token_data["feedToken"]
            )
            logger.info("Successfully logged in to AngelOne")
            return token_data
        else:
            raise Exception(f"Login failed: {result.get('message')}")
    
    async def logout(self) -> bool:
        """Logout and invalidate tokens."""
        try:
            data = {"clientcode": self.config.client_id}
            await self._make_request("POST", self.config.logout_endpoint, data)
            token_manager.clear_tokens()
            logger.info("Successfully logged out from AngelOne")
            return True
        except Exception as e:
            logger.error(f"Logout failed: {e}")
            return False
    
    async def refresh_tokens(self) -> Dict[str, Any]:
        """Refresh authentication tokens."""
        if not token_manager.refresh_token:
            raise Exception("No refresh token available")
        
        data = {"refreshToken": token_manager.refresh_token}
        result = await self._make_request(
            "POST",
            self.config.token_refresh_endpoint,
            data,
            authenticated=False
        )
        
        if result.get("status") and result.get("data"):
            token_data = result["data"]
            token_manager.set_tokens(
                jwt_token=token_data["jwtToken"],
                refresh_token=token_data["refreshToken"],
                feed_token=token_manager.feed_token or ""
            )
            return token_data
        else:
            raise Exception(f"Token refresh failed: {result.get('message')}")
    
    async def ensure_authenticated(self) -> bool:
        """Ensure we have valid authentication tokens."""
        if token_manager.is_token_valid():
            return True
        
        async with token_manager._lock:
            # Double-check after acquiring lock
            if token_manager.is_token_valid():
                return True
            
            if token_manager.refresh_token:
                try:
                    await self.refresh_tokens()
                    return True
                except Exception:
                    pass
            
            # Full login required
            await self.login()
            return True
    
    # -------------------------------------------------------------------------
    # Market Data - REST
    # -------------------------------------------------------------------------
    
    async def get_ltp(self, exchange: str, symbol_token: str) -> Dict[str, Any]:
        """
        Get Last Traded Price for a symbol.
        
        Args:
            exchange: Exchange code (NSE, BSE, NFO, MCX)
            symbol_token: Instrument token
            
        Returns:
            Dict with ltp, open, high, low, close, etc.
        """
        await self.ensure_authenticated()
        
        data = {
            "mode": "LTP",
            "exchangeTokens": {
                exchange: [symbol_token]
            }
        }
        
        result = await self._make_request(
            "POST",
            self.config.ltp_endpoint,
            data
        )
        
        if result.get("status") and result.get("data"):
            return result["data"]
        return {}
    
    async def get_full_quote(self, exchange: str, symbol_token: str) -> Dict[str, Any]:
        """
        Get full market quote including depth.
        
        Args:
            exchange: Exchange code
            symbol_token: Instrument token
            
        Returns:
            Dict with complete market data
        """
        await self.ensure_authenticated()
        
        data = {
            "mode": "FULL",
            "exchangeTokens": {
                exchange: [symbol_token]
            }
        }
        
        result = await self._make_request(
            "POST",
            self.config.ltp_endpoint,
            data
        )
        
        if result.get("status") and result.get("data"):
            return result["data"]
        return {}
    
    async def get_candle_data(
        self,
        exchange: str,
        symbol_token: str,
        interval: str,
        from_date: str,
        to_date: str
    ) -> List[Dict[str, Any]]:
        """
        Get historical candle data.
        
        Args:
            exchange: Exchange code (NSE, BSE, NFO, MCX)
            symbol_token: Instrument token
            interval: Candle interval (ONE_MINUTE, FIVE_MINUTE, FIFTEEN_MINUTE,
                     THIRTY_MINUTE, ONE_HOUR, ONE_DAY)
            from_date: Start date (YYYY-MM-DD HH:MM)
            to_date: End date (YYYY-MM-DD HH:MM)
            
        Returns:
            List of candle data [timestamp, open, high, low, close, volume]
        """
        await self.ensure_authenticated()
        
        data = {
            "exchange": exchange,
            "symboltoken": symbol_token,
            "interval": interval,
            "fromdate": from_date,
            "todate": to_date
        }
        
        result = await self._make_request(
            "POST",
            self.config.candle_endpoint,
            data
        )
        
        if result.get("status") and result.get("data"):
            return result["data"]
        return []


# =============================================================================
# MCX Instrument Mapping
# =============================================================================

# Token mapping for MCX instruments
# These need to be updated periodically from AngelOne instrument master
MCX_INSTRUMENTS = {
    "GOLD": {
        "token": "234654",  # Example token - needs to be fetched from instrument master
        "exchange": "MCX",
        "name": "Gold",
        "lot_size": 1,
        "tick_size": 1.0,
        "multiplier": 100,  # 1 lot = 100 grams
    },
    "GOLDM": {
        "token": "234655",
        "exchange": "MCX",
        "name": "Gold Mini",
        "lot_size": 1,
        "tick_size": 1.0,
        "multiplier": 10,
    },
    "SILVER": {
        "token": "234656",
        "exchange": "MCX",
        "name": "Silver",
        "lot_size": 1,
        "tick_size": 1.0,
        "multiplier": 30,  # 1 lot = 30 kg
    },
    "SILVERM": {
        "token": "234657",
        "exchange": "MCX",
        "name": "Silver Mini",
        "lot_size": 1,
        "tick_size": 1.0,
        "multiplier": 5,
    },
    "CRUDEOIL": {
        "token": "234658",
        "exchange": "MCX",
        "name": "Crude Oil",
        "lot_size": 1,
        "tick_size": 1.0,
        "multiplier": 100,  # 1 lot = 100 barrels
    },
    "NATURALGAS": {
        "token": "234659",
        "exchange": "MCX",
        "name": "Natural Gas",
        "lot_size": 1,
        "tick_size": 0.10,
        "multiplier": 1250,
    },
    "COPPER": {
        "token": "234660",
        "exchange": "MCX",
        "name": "Copper",
        "lot_size": 1,
        "tick_size": 0.05,
        "multiplier": 2500,
    },
}


def get_instrument_info(symbol: str) -> Optional[Dict[str, Any]]:
    """Get instrument information by symbol."""
    # Handle both "GOLD" and "MCX:GOLD" formats
    if ":" in symbol:
        _, symbol = symbol.split(":", 1)
    return MCX_INSTRUMENTS.get(symbol.upper())


# =============================================================================
# Singleton Client Instance
# =============================================================================

_client: Optional[AngelOneClient] = None


def get_angelone_client() -> AngelOneClient:
    """Get or create AngelOne client instance."""
    global _client
    if _client is None:
        _client = AngelOneClient()
    return _client


async def close_angelone_client():
    """Close the AngelOne client."""
    global _client
    if _client:
        await _client.close()
        _client = None
