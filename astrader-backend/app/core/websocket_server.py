"""
Internal WebSocket Server for Broadcasting Market Data to Frontend Clients.

This module provides:
1. WebSocket server for frontend connections
2. Broadcasting market data to subscribed clients
3. User authentication for WebSocket connections
4. Position and P&L updates in real-time

Architecture:
    AngelOne WS -> Market Data Manager -> Internal WS Server -> Frontend Clients
"""

import asyncio
import json
import logging
from datetime import datetime
from typing import Any, Callable, Dict, List, Optional, Set
from dataclasses import dataclass, field

from fastapi import WebSocket, WebSocketDisconnect
from jose import jwt, JWTError

from app.core.config import settings
from app.core.angelone_websocket import MarketTick

logger = logging.getLogger(__name__)


# =============================================================================
# Connection Manager
# =============================================================================

@dataclass
class ClientConnection:
    """Represents a connected WebSocket client."""
    websocket: WebSocket
    user_id: Optional[str] = None
    subscribed_symbols: Set[str] = field(default_factory=set)
    connected_at: datetime = field(default_factory=datetime.now)
    last_activity: datetime = field(default_factory=datetime.now)


class ConnectionManager:
    """
    Manages WebSocket connections from frontend clients.
    
    Features:
    - Authentication via JWT token
    - Symbol subscription management
    - Broadcasting market data to relevant clients
    - Position/P&L updates per user
    """
    
    def __init__(self):
        # All active connections
        self._connections: Dict[str, ClientConnection] = {}  # connection_id -> ClientConnection
        
        # Symbol to connections mapping for efficient broadcasting
        self._symbol_subscribers: Dict[str, Set[str]] = {}  # symbol -> set of connection_ids
        
        # User to connections mapping for personalized updates
        self._user_connections: Dict[str, Set[str]] = {}  # user_id -> set of connection_ids
        
        self._lock = asyncio.Lock()
    
    async def connect(
        self,
        websocket: WebSocket,
        connection_id: str,
        token: Optional[str] = None
    ) -> bool:
        """
        Accept a new WebSocket connection.
        
        Args:
            websocket: The WebSocket connection
            connection_id: Unique identifier for this connection
            token: Optional JWT token for authentication
            
        Returns:
            True if connection accepted, False otherwise
        """
        try:
            await websocket.accept()
            
            user_id = None
            if token:
                user_id = self._verify_token(token)
            
            async with self._lock:
                self._connections[connection_id] = ClientConnection(
                    websocket=websocket,
                    user_id=user_id
                )
                
                if user_id:
                    if user_id not in self._user_connections:
                        self._user_connections[user_id] = set()
                    self._user_connections[user_id].add(connection_id)
            
            logger.info(f"Client connected: {connection_id} (user: {user_id or 'anonymous'})")
            
            # Send connection acknowledgment
            await self._send_to_connection(connection_id, {
                "type": "connected",
                "connectionId": connection_id,
                "authenticated": user_id is not None,
                "timestamp": datetime.now().isoformat()
            })
            
            return True
            
        except Exception as e:
            logger.error(f"Connection failed: {e}")
            return False
    
    async def disconnect(self, connection_id: str):
        """Remove a WebSocket connection."""
        async with self._lock:
            if connection_id not in self._connections:
                return
            
            conn = self._connections[connection_id]
            
            # Remove from symbol subscriptions
            for symbol in conn.subscribed_symbols:
                if symbol in self._symbol_subscribers:
                    self._symbol_subscribers[symbol].discard(connection_id)
                    if not self._symbol_subscribers[symbol]:
                        del self._symbol_subscribers[symbol]
            
            # Remove from user connections
            if conn.user_id and conn.user_id in self._user_connections:
                self._user_connections[conn.user_id].discard(connection_id)
                if not self._user_connections[conn.user_id]:
                    del self._user_connections[conn.user_id]
            
            del self._connections[connection_id]
        
        logger.info(f"Client disconnected: {connection_id}")
    
    def _verify_token(self, token: str) -> Optional[str]:
        """Verify JWT token and extract user ID."""
        try:
            payload = jwt.decode(
                token,
                settings.supabase_jwt_secret,
                algorithms=["HS256"],
                audience="authenticated"
            )
            return payload.get("sub")
        except JWTError as e:
            logger.warning(f"Token verification failed: {e}")
            return None
    
    async def authenticate(self, connection_id: str, token: str) -> bool:
        """
        Authenticate an existing connection with a token.
        
        Used when client sends token after initial connection.
        """
        user_id = self._verify_token(token)
        if not user_id:
            return False
        
        async with self._lock:
            if connection_id not in self._connections:
                return False
            
            conn = self._connections[connection_id]
            conn.user_id = user_id
            
            if user_id not in self._user_connections:
                self._user_connections[user_id] = set()
            self._user_connections[user_id].add(connection_id)
        
        await self._send_to_connection(connection_id, {
            "type": "authenticated",
            "userId": user_id,
            "timestamp": datetime.now().isoformat()
        })
        
        return True
    
    async def subscribe(self, connection_id: str, symbols: List[str]) -> bool:
        """
        Subscribe a connection to receive updates for specific symbols.
        
        Args:
            connection_id: The connection to subscribe
            symbols: List of symbols in format "EXCHANGE:SYMBOL"
            
        Returns:
            True if subscription successful
        """
        async with self._lock:
            if connection_id not in self._connections:
                return False
            
            conn = self._connections[connection_id]
            
            for symbol in symbols:
                symbol = symbol.upper()
                conn.subscribed_symbols.add(symbol)
                
                if symbol not in self._symbol_subscribers:
                    self._symbol_subscribers[symbol] = set()
                self._symbol_subscribers[symbol].add(connection_id)
        
        await self._send_to_connection(connection_id, {
            "type": "subscribed",
            "symbols": symbols,
            "timestamp": datetime.now().isoformat()
        })
        
        logger.debug(f"Connection {connection_id} subscribed to {symbols}")
        return True
    
    async def unsubscribe(self, connection_id: str, symbols: List[str]) -> bool:
        """Unsubscribe a connection from symbols."""
        async with self._lock:
            if connection_id not in self._connections:
                return False
            
            conn = self._connections[connection_id]
            
            for symbol in symbols:
                symbol = symbol.upper()
                conn.subscribed_symbols.discard(symbol)
                
                if symbol in self._symbol_subscribers:
                    self._symbol_subscribers[symbol].discard(connection_id)
                    if not self._symbol_subscribers[symbol]:
                        del self._symbol_subscribers[symbol]
        
        await self._send_to_connection(connection_id, {
            "type": "unsubscribed",
            "symbols": symbols,
            "timestamp": datetime.now().isoformat()
        })
        
        return True
    
    async def broadcast_tick(self, tick: MarketTick):
        """
        Broadcast a market tick to all subscribed clients.
        
        Args:
            tick: The market tick to broadcast
        """
        symbol = f"{tick.exchange}:{tick.token}"
        
        # Get all connections subscribed to this symbol
        connection_ids = self._symbol_subscribers.get(symbol, set()).copy()
        
        if not connection_ids:
            return
        
        message = {
            "type": "tick",
            "data": tick.to_dict()
        }
        
        # Send to all subscribed connections
        await asyncio.gather(
            *[self._send_to_connection(conn_id, message) for conn_id in connection_ids],
            return_exceptions=True
        )
    
    async def broadcast_to_symbol(self, symbol: str, message: Dict[str, Any]):
        """Broadcast a message to all clients subscribed to a symbol."""
        symbol = symbol.upper()
        connection_ids = self._symbol_subscribers.get(symbol, set()).copy()
        
        await asyncio.gather(
            *[self._send_to_connection(conn_id, message) for conn_id in connection_ids],
            return_exceptions=True
        )
    
    async def send_to_user(self, user_id: str, message: Dict[str, Any]):
        """Send a message to all connections for a specific user."""
        connection_ids = self._user_connections.get(user_id, set()).copy()
        
        await asyncio.gather(
            *[self._send_to_connection(conn_id, message) for conn_id in connection_ids],
            return_exceptions=True
        )
    
    async def broadcast_all(self, message: Dict[str, Any]):
        """Broadcast a message to all connected clients."""
        await asyncio.gather(
            *[self._send_to_connection(conn_id, message) for conn_id in self._connections.keys()],
            return_exceptions=True
        )
    
    async def _send_to_connection(self, connection_id: str, message: Dict[str, Any]) -> bool:
        """Send a message to a specific connection."""
        if connection_id not in self._connections:
            return False
        
        conn = self._connections[connection_id]
        
        try:
            await conn.websocket.send_json(message)
            conn.last_activity = datetime.now()
            return True
        except Exception as e:
            logger.warning(f"Failed to send to {connection_id}: {e}")
            # Schedule disconnection for broken connections
            asyncio.create_task(self.disconnect(connection_id))
            return False
    
    def get_subscribed_symbols(self) -> Set[str]:
        """Get all symbols that have at least one subscriber."""
        return set(self._symbol_subscribers.keys())
    
    def get_connection_count(self) -> int:
        """Get the number of active connections."""
        return len(self._connections)
    
    def get_user_count(self) -> int:
        """Get the number of unique authenticated users."""
        return len(self._user_connections)


# =============================================================================
# Market Data Manager
# =============================================================================

class MarketDataManager:
    """
    Manages market data flow between AngelOne WebSocket and frontend clients.
    
    Responsibilities:
    - Subscribe to AngelOne for symbols that clients need
    - Cache latest prices for quick access
    - Calculate and broadcast position P&L updates
    """
    
    def __init__(self, connection_manager: ConnectionManager):
        self.connection_manager = connection_manager
        
        # Latest prices cache
        self._latest_prices: Dict[str, MarketTick] = {}
        
        # Price update callbacks (for trading engine)
        self._price_callbacks: List[Callable[[MarketTick], None]] = []
    
    def on_tick_received(self, tick: MarketTick):
        """
        Handle incoming tick from AngelOne WebSocket.
        
        This is called by the AngelOne WebSocket when new data arrives.
        """
        symbol = f"{tick.exchange}:{tick.token}"
        
        # Update cache
        self._latest_prices[symbol] = tick
        
        # Broadcast to subscribed clients
        asyncio.create_task(self.connection_manager.broadcast_tick(tick))
        
        # Invoke registered callbacks
        for callback in self._price_callbacks:
            try:
                callback(tick)
            except Exception as e:
                logger.error(f"Price callback error: {e}")
    
    def get_latest_price(self, symbol: str) -> Optional[float]:
        """Get the latest price for a symbol."""
        tick = self._latest_prices.get(symbol.upper())
        return tick.ltp if tick else None
    
    def get_latest_tick(self, symbol: str) -> Optional[MarketTick]:
        """Get the latest tick data for a symbol."""
        return self._latest_prices.get(symbol.upper())
    
    def register_price_callback(self, callback: Callable[[MarketTick], None]):
        """Register a callback to be called on every price update."""
        self._price_callbacks.append(callback)
    
    def unregister_price_callback(self, callback: Callable[[MarketTick], None]):
        """Unregister a price callback."""
        if callback in self._price_callbacks:
            self._price_callbacks.remove(callback)


# =============================================================================
# Message Handler
# =============================================================================

async def handle_client_message(
    connection_manager: ConnectionManager,
    connection_id: str,
    message: Dict[str, Any]
) -> Dict[str, Any]:
    """
    Handle incoming WebSocket message from a client.
    
    Message types:
    - authenticate: {type: "authenticate", token: "..."}
    - subscribe: {type: "subscribe", symbols: [...]}
    - unsubscribe: {type: "unsubscribe", symbols: [...]}
    - ping: {type: "ping"}
    
    Returns:
        Response message to send back to client
    """
    msg_type = message.get("type", "").lower()
    
    if msg_type == "authenticate":
        token = message.get("token", "")
        success = await connection_manager.authenticate(connection_id, token)
        return {
            "type": "auth_response",
            "success": success,
            "timestamp": datetime.now().isoformat()
        }
    
    elif msg_type == "subscribe":
        symbols = message.get("symbols", [])
        if not isinstance(symbols, list):
            symbols = [symbols]
        success = await connection_manager.subscribe(connection_id, symbols)
        return {
            "type": "subscribe_response",
            "success": success,
            "symbols": symbols,
            "timestamp": datetime.now().isoformat()
        }
    
    elif msg_type == "unsubscribe":
        symbols = message.get("symbols", [])
        if not isinstance(symbols, list):
            symbols = [symbols]
        success = await connection_manager.unsubscribe(connection_id, symbols)
        return {
            "type": "unsubscribe_response",
            "success": success,
            "symbols": symbols,
            "timestamp": datetime.now().isoformat()
        }
    
    elif msg_type == "ping":
        return {
            "type": "pong",
            "timestamp": datetime.now().isoformat()
        }
    
    else:
        return {
            "type": "error",
            "message": f"Unknown message type: {msg_type}",
            "timestamp": datetime.now().isoformat()
        }


# =============================================================================
# Singleton Instances
# =============================================================================

_connection_manager: Optional[ConnectionManager] = None
_market_data_manager: Optional[MarketDataManager] = None


def get_connection_manager() -> ConnectionManager:
    """Get or create ConnectionManager instance."""
    global _connection_manager
    if _connection_manager is None:
        _connection_manager = ConnectionManager()
    return _connection_manager


def get_market_data_manager() -> MarketDataManager:
    """Get or create MarketDataManager instance."""
    global _market_data_manager
    if _market_data_manager is None:
        _market_data_manager = MarketDataManager(get_connection_manager())
    return _market_data_manager
