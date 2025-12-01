"""
AngelOne SmartAPI WebSocket Client for Live Market Data.

This module handles:
1. WebSocket connection to AngelOne for real-time data
2. Subscription management for instruments
3. Data parsing and broadcasting to internal subscribers

Protocol Reference: https://smartapi.angelbroking.com/docs/WebSocket
"""

import asyncio
import json
import logging
import struct
from datetime import datetime
from enum import IntEnum
from typing import Any, Callable, Dict, List, Optional, Set

import websockets
from websockets.exceptions import ConnectionClosed

from app.core.angelone import get_angelone_client, token_manager, MCX_INSTRUMENTS

logger = logging.getLogger(__name__)


# =============================================================================
# WebSocket Data Modes
# =============================================================================

class SubscriptionMode(IntEnum):
    """Subscription modes for market data."""
    LTP = 1           # Last Traded Price only
    QUOTE = 2         # LTP + OHLC + Volume
    SNAP_QUOTE = 3    # Full market depth


class ExchangeType(IntEnum):
    """Exchange type codes for AngelOne WebSocket."""
    NSE_CM = 1    # NSE Cash Market
    NSE_FO = 2    # NSE F&O
    BSE_CM = 3    # BSE Cash Market
    BSE_FO = 4    # BSE F&O
    MCX_FO = 5    # MCX F&O
    NCX_FO = 7    # NCX F&O
    CDE_FO = 13   # CDE F&O


# Map exchange names to codes
EXCHANGE_MAP = {
    "NSE": ExchangeType.NSE_CM,
    "NFO": ExchangeType.NSE_FO,
    "BSE": ExchangeType.BSE_CM,
    "BFO": ExchangeType.BSE_FO,
    "MCX": ExchangeType.MCX_FO,
    "NCX": ExchangeType.NCX_FO,
    "CDE": ExchangeType.CDE_FO,
}


# =============================================================================
# Data Structures for Parsed Market Data
# =============================================================================

class MarketTick:
    """Represents a single market data tick."""
    
    def __init__(
        self,
        token: str,
        exchange: str,
        ltp: float,
        last_traded_qty: int = 0,
        avg_price: float = 0.0,
        volume: int = 0,
        total_buy_qty: int = 0,
        total_sell_qty: int = 0,
        open: float = 0.0,
        high: float = 0.0,
        low: float = 0.0,
        close: float = 0.0,
        last_traded_time: Optional[datetime] = None,
        oi: int = 0,
        oi_day_high: int = 0,
        oi_day_low: int = 0,
        timestamp: Optional[datetime] = None
    ):
        self.token = token
        self.exchange = exchange
        self.ltp = ltp
        self.last_traded_qty = last_traded_qty
        self.avg_price = avg_price
        self.volume = volume
        self.total_buy_qty = total_buy_qty
        self.total_sell_qty = total_sell_qty
        self.open = open
        self.high = high
        self.low = low
        self.close = close
        self.last_traded_time = last_traded_time
        self.oi = oi
        self.oi_day_high = oi_day_high
        self.oi_day_low = oi_day_low
        self.timestamp = timestamp or datetime.now()
    
    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary."""
        return {
            "token": self.token,
            "exchange": self.exchange,
            "ltp": self.ltp,
            "lastTradedQty": self.last_traded_qty,
            "avgPrice": self.avg_price,
            "volume": self.volume,
            "totalBuyQty": self.total_buy_qty,
            "totalSellQty": self.total_sell_qty,
            "open": self.open,
            "high": self.high,
            "low": self.low,
            "close": self.close,
            "lastTradedTime": self.last_traded_time.isoformat() if self.last_traded_time else None,
            "oi": self.oi,
            "oiDayHigh": self.oi_day_high,
            "oiDayLow": self.oi_day_low,
            "timestamp": self.timestamp.isoformat(),
            "change": round(self.ltp - self.close, 2) if self.close else 0,
            "changePercent": round(((self.ltp - self.close) / self.close) * 100, 2) if self.close else 0
        }


# =============================================================================
# Binary Data Parser
# =============================================================================

class BinaryDataParser:
    """Parse binary data received from AngelOne WebSocket."""
    
    @staticmethod
    def parse_ltp_data(data: bytes) -> MarketTick:
        """Parse LTP mode binary data."""
        # LTP packet: 8 bytes
        # subscription_mode (1) + exchange_type (1) + token (25) + ltp (8)
        # Simplified parsing - actual implementation depends on AngelOne's binary format
        
        try:
            # This is a simplified example - actual format may differ
            subscription_mode = data[0]
            exchange_type = data[1]
            
            # Token is typically a string, padded
            token = data[2:27].decode('utf-8').strip('\x00')
            
            # LTP as 64-bit integer (needs division by 100 for actual price)
            ltp = struct.unpack('<q', data[27:35])[0] / 100
            
            # Map exchange type back to name
            exchange = {v: k for k, v in EXCHANGE_MAP.items()}.get(exchange_type, "UNKNOWN")
            
            return MarketTick(
                token=token,
                exchange=exchange,
                ltp=ltp
            )
        except Exception as e:
            logger.error(f"Error parsing LTP data: {e}")
            raise
    
    @staticmethod
    def parse_quote_data(data: bytes) -> MarketTick:
        """Parse Quote mode binary data."""
        try:
            subscription_mode = data[0]
            exchange_type = data[1]
            token = data[2:27].decode('utf-8').strip('\x00')
            
            # Parse additional fields for Quote mode
            ltp = struct.unpack('<q', data[27:35])[0] / 100
            last_traded_qty = struct.unpack('<q', data[35:43])[0]
            avg_price = struct.unpack('<q', data[43:51])[0] / 100
            volume = struct.unpack('<q', data[51:59])[0]
            total_buy_qty = struct.unpack('<q', data[59:67])[0]
            total_sell_qty = struct.unpack('<q', data[67:75])[0]
            open_price = struct.unpack('<q', data[75:83])[0] / 100
            high_price = struct.unpack('<q', data[83:91])[0] / 100
            low_price = struct.unpack('<q', data[91:99])[0] / 100
            close_price = struct.unpack('<q', data[99:107])[0] / 100
            
            exchange = {v: k for k, v in EXCHANGE_MAP.items()}.get(exchange_type, "UNKNOWN")
            
            return MarketTick(
                token=token,
                exchange=exchange,
                ltp=ltp,
                last_traded_qty=last_traded_qty,
                avg_price=avg_price,
                volume=volume,
                total_buy_qty=total_buy_qty,
                total_sell_qty=total_sell_qty,
                open=open_price,
                high=high_price,
                low=low_price,
                close=close_price
            )
        except Exception as e:
            logger.error(f"Error parsing Quote data: {e}")
            raise
    
    @staticmethod
    def parse(data: bytes) -> Optional[MarketTick]:
        """Parse binary data based on subscription mode."""
        if len(data) < 35:
            return None
        
        subscription_mode = data[0]
        
        if subscription_mode == SubscriptionMode.LTP:
            return BinaryDataParser.parse_ltp_data(data)
        elif subscription_mode == SubscriptionMode.QUOTE:
            return BinaryDataParser.parse_quote_data(data)
        else:
            logger.warning(f"Unknown subscription mode: {subscription_mode}")
            return None


# =============================================================================
# WebSocket Client
# =============================================================================

class AngelOneWebSocket:
    """
    WebSocket client for AngelOne live market data.
    
    Usage:
        ws = AngelOneWebSocket()
        await ws.connect()
        await ws.subscribe(["MCX:GOLD", "MCX:SILVER"])
        
        # Register callback for tick updates
        ws.on_tick = lambda tick: print(tick.to_dict())
        
        await ws.run()
    """
    
    WS_URL = "wss://smartapisocket.angelone.in/smart-stream"
    HEARTBEAT_INTERVAL = 30  # seconds
    RECONNECT_DELAY = 5  # seconds
    MAX_RECONNECT_ATTEMPTS = 10
    
    def __init__(self):
        self._ws: Optional[websockets.WebSocketClientProtocol] = None
        self._subscriptions: Dict[str, Set[str]] = {}  # exchange -> set of tokens
        self._connected = False
        self._running = False
        self._reconnect_attempts = 0
        
        # Callbacks
        self.on_tick: Optional[Callable[[MarketTick], None]] = None
        self.on_connect: Optional[Callable[[], None]] = None
        self.on_disconnect: Optional[Callable[[str], None]] = None
        self.on_error: Optional[Callable[[Exception], None]] = None
        
        # Internal state
        self._latest_prices: Dict[str, MarketTick] = {}  # symbol -> latest tick
        self._heartbeat_task: Optional[asyncio.Task] = None
    
    @property
    def is_connected(self) -> bool:
        """Check if WebSocket is connected."""
        return self._connected and self._ws is not None and not self._ws.closed
    
    @property
    def latest_prices(self) -> Dict[str, MarketTick]:
        """Get latest prices for all subscribed instruments."""
        return self._latest_prices.copy()
    
    def get_latest_price(self, symbol: str) -> Optional[MarketTick]:
        """Get latest price for a specific symbol."""
        return self._latest_prices.get(symbol)
    
    async def connect(self) -> bool:
        """
        Connect to AngelOne WebSocket.
        
        Returns:
            True if connection successful, False otherwise
        """
        # Ensure we have valid tokens
        client = get_angelone_client()
        await client.ensure_authenticated()
        
        if not token_manager.feed_token:
            logger.error("No feed token available for WebSocket connection")
            return False
        
        try:
            # Construct WebSocket URL with authentication
            ws_url = f"{self.WS_URL}?clientCode={client.config.client_id}&feedToken={token_manager.feed_token}&apiKey={client.config.api_key}"
            
            self._ws = await websockets.connect(
                ws_url,
                ping_interval=20,
                ping_timeout=10,
                close_timeout=5
            )
            
            self._connected = True
            self._reconnect_attempts = 0
            
            logger.info("Connected to AngelOne WebSocket")
            
            if self.on_connect:
                self.on_connect()
            
            # Start heartbeat
            self._heartbeat_task = asyncio.create_task(self._send_heartbeat())
            
            return True
            
        except Exception as e:
            logger.error(f"WebSocket connection failed: {e}")
            if self.on_error:
                self.on_error(e)
            return False
    
    async def disconnect(self):
        """Disconnect from WebSocket."""
        self._running = False
        self._connected = False
        
        if self._heartbeat_task:
            self._heartbeat_task.cancel()
            try:
                await self._heartbeat_task
            except asyncio.CancelledError:
                pass
        
        if self._ws:
            await self._ws.close()
            self._ws = None
        
        logger.info("Disconnected from AngelOne WebSocket")
    
    async def _send_heartbeat(self):
        """Send periodic heartbeat to keep connection alive."""
        while self._connected:
            try:
                await asyncio.sleep(self.HEARTBEAT_INTERVAL)
                if self.is_connected:
                    await self._ws.ping()
            except asyncio.CancelledError:
                break
            except Exception as e:
                logger.warning(f"Heartbeat failed: {e}")
    
    async def subscribe(
        self,
        symbols: List[str],
        mode: SubscriptionMode = SubscriptionMode.QUOTE
    ) -> bool:
        """
        Subscribe to market data for given symbols.
        
        Args:
            symbols: List of symbols in format "EXCHANGE:SYMBOL" (e.g., "MCX:GOLD")
            mode: Subscription mode (LTP, QUOTE, SNAP_QUOTE)
            
        Returns:
            True if subscription successful
        """
        if not self.is_connected:
            logger.error("Cannot subscribe: WebSocket not connected")
            return False
        
        # Group symbols by exchange
        exchange_tokens: Dict[int, List[str]] = {}
        
        for symbol in symbols:
            if ":" in symbol:
                exchange, sym = symbol.split(":", 1)
            else:
                exchange = "MCX"
                sym = symbol
            
            # Get instrument info
            instrument = MCX_INSTRUMENTS.get(sym.upper())
            if not instrument:
                logger.warning(f"Unknown instrument: {sym}")
                continue
            
            exchange_code = EXCHANGE_MAP.get(exchange.upper())
            if not exchange_code:
                logger.warning(f"Unknown exchange: {exchange}")
                continue
            
            if exchange_code not in exchange_tokens:
                exchange_tokens[exchange_code] = []
            
            exchange_tokens[exchange_code].append(instrument["token"])
            
            # Track subscription
            if exchange not in self._subscriptions:
                self._subscriptions[exchange] = set()
            self._subscriptions[exchange].add(instrument["token"])
        
        if not exchange_tokens:
            return False
        
        # Build subscription request
        subscribe_request = {
            "correlationID": f"sub_{int(datetime.now().timestamp())}",
            "action": 1,  # Subscribe
            "params": {
                "mode": int(mode),
                "tokenList": [
                    {
                        "exchangeType": ex,
                        "tokens": tokens
                    }
                    for ex, tokens in exchange_tokens.items()
                ]
            }
        }
        
        try:
            await self._ws.send(json.dumps(subscribe_request))
            logger.info(f"Subscribed to {len(symbols)} instruments")
            return True
        except Exception as e:
            logger.error(f"Subscription failed: {e}")
            return False
    
    async def unsubscribe(self, symbols: List[str]) -> bool:
        """
        Unsubscribe from market data for given symbols.
        
        Args:
            symbols: List of symbols to unsubscribe
            
        Returns:
            True if unsubscription successful
        """
        if not self.is_connected:
            return False
        
        exchange_tokens: Dict[int, List[str]] = {}
        
        for symbol in symbols:
            if ":" in symbol:
                exchange, sym = symbol.split(":", 1)
            else:
                exchange = "MCX"
                sym = symbol
            
            instrument = MCX_INSTRUMENTS.get(sym.upper())
            if not instrument:
                continue
            
            exchange_code = EXCHANGE_MAP.get(exchange.upper())
            if not exchange_code:
                continue
            
            if exchange_code not in exchange_tokens:
                exchange_tokens[exchange_code] = []
            
            exchange_tokens[exchange_code].append(instrument["token"])
            
            # Remove from tracked subscriptions
            if exchange in self._subscriptions:
                self._subscriptions[exchange].discard(instrument["token"])
        
        if not exchange_tokens:
            return False
        
        unsubscribe_request = {
            "correlationID": f"unsub_{int(datetime.now().timestamp())}",
            "action": 0,  # Unsubscribe
            "params": {
                "mode": int(SubscriptionMode.QUOTE),
                "tokenList": [
                    {
                        "exchangeType": ex,
                        "tokens": tokens
                    }
                    for ex, tokens in exchange_tokens.items()
                ]
            }
        }
        
        try:
            await self._ws.send(json.dumps(unsubscribe_request))
            logger.info(f"Unsubscribed from {len(symbols)} instruments")
            return True
        except Exception as e:
            logger.error(f"Unsubscription failed: {e}")
            return False
    
    async def run(self):
        """
        Run the WebSocket client, processing incoming messages.
        
        This is the main event loop for receiving market data.
        """
        self._running = True
        
        while self._running:
            try:
                if not self.is_connected:
                    if self._reconnect_attempts >= self.MAX_RECONNECT_ATTEMPTS:
                        logger.error("Max reconnection attempts reached")
                        break
                    
                    logger.info(f"Attempting to reconnect ({self._reconnect_attempts + 1}/{self.MAX_RECONNECT_ATTEMPTS})")
                    await asyncio.sleep(self.RECONNECT_DELAY)
                    
                    if await self.connect():
                        # Re-subscribe to previous subscriptions
                        for exchange, tokens in self._subscriptions.items():
                            symbols = [f"{exchange}:{t}" for t in tokens]
                            await self.subscribe(symbols)
                    else:
                        self._reconnect_attempts += 1
                        continue
                
                # Receive and process messages
                try:
                    message = await asyncio.wait_for(
                        self._ws.recv(),
                        timeout=60
                    )
                    
                    await self._process_message(message)
                    
                except asyncio.TimeoutError:
                    # No message received, send ping to check connection
                    try:
                        pong = await self._ws.ping()
                        await asyncio.wait_for(pong, timeout=10)
                    except:
                        logger.warning("Ping failed, connection may be lost")
                        self._connected = False
                
            except ConnectionClosed as e:
                logger.warning(f"WebSocket connection closed: {e}")
                self._connected = False
                if self.on_disconnect:
                    self.on_disconnect(str(e))
                
            except Exception as e:
                logger.error(f"Error in WebSocket loop: {e}")
                if self.on_error:
                    self.on_error(e)
                await asyncio.sleep(1)
        
        await self.disconnect()
    
    async def _process_message(self, message: bytes | str):
        """Process incoming WebSocket message."""
        try:
            if isinstance(message, bytes):
                # Binary message - market data
                tick = BinaryDataParser.parse(message)
                if tick:
                    # Store latest price
                    symbol = f"{tick.exchange}:{tick.token}"
                    self._latest_prices[symbol] = tick
                    
                    # Invoke callback
                    if self.on_tick:
                        self.on_tick(tick)
            else:
                # JSON message - control/status
                data = json.loads(message)
                logger.debug(f"Received control message: {data}")
                
        except Exception as e:
            logger.error(f"Error processing message: {e}")


# =============================================================================
# Singleton Instance
# =============================================================================

_websocket: Optional[AngelOneWebSocket] = None


def get_angelone_websocket() -> AngelOneWebSocket:
    """Get or create AngelOne WebSocket instance."""
    global _websocket
    if _websocket is None:
        _websocket = AngelOneWebSocket()
    return _websocket


async def close_angelone_websocket():
    """Close the WebSocket connection."""
    global _websocket
    if _websocket:
        await _websocket.disconnect()
        _websocket = None
