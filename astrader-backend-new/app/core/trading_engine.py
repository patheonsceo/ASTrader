"""
Trading Engine for Simulated Order Execution and Position Management.

This is the CORE of the trading simulation platform.
All trading happens with POINTS (equivalent to deposited INR) but uses REAL market prices.

Key Features:
1. Simulated order execution at real market prices
2. Position tracking with real-time P&L
3. Margin calculation and management
4. Stop-loss and take-profit automation
5. Intraday position auto-square-off

NO REAL MONEY IS TRADED - Only points are used.
"""

import asyncio
import logging
from datetime import datetime, time, timezone, timedelta
from decimal import Decimal, ROUND_DOWN
from enum import Enum
from typing import Any, Dict, List, Optional, Tuple
from dataclasses import dataclass, field
import uuid

from app.core.config import settings
from app.core.mongodb import get_database
from app.core.supabase import supabase
from app.core.websocket_server import get_market_data_manager, get_connection_manager
from app.core.angelone_websocket import MarketTick

logger = logging.getLogger(__name__)


# =============================================================================
# Enums and Constants
# =============================================================================

class OrderType(str, Enum):
    MARKET = "MARKET"
    LIMIT = "LIMIT"
    STOP = "STOP"
    STOP_LIMIT = "STOP_LIMIT"


class OrderSide(str, Enum):
    BUY = "BUY"
    SELL = "SELL"


class OrderStatus(str, Enum):
    PENDING = "PENDING"
    OPEN = "OPEN"           # For limit orders waiting to be triggered
    EXECUTED = "EXECUTED"
    PARTIALLY_FILLED = "PARTIALLY_FILLED"
    CANCELLED = "CANCELLED"
    REJECTED = "REJECTED"
    EXPIRED = "EXPIRED"


class PositionType(str, Enum):
    INTRADAY = "INTRADAY"
    CARRY_FORWARD = "CARRY_FORWARD"


class PositionSide(str, Enum):
    LONG = "LONG"
    SHORT = "SHORT"


# Margin requirements
MARGIN_REQUIREMENTS = {
    PositionType.INTRADAY: Decimal("0.20"),      # 20% margin for intraday
    PositionType.CARRY_FORWARD: Decimal("0.50"), # 50% margin for overnight
}

# MCX trading hours (IST)
MCX_MARKET_OPEN = time(9, 0)   # 9:00 AM IST
MCX_MARKET_CLOSE = time(23, 30) # 11:30 PM IST
MCX_INTRADAY_CUTOFF = time(23, 25)  # 5 minutes before market close


# =============================================================================
# Instrument Configuration
# =============================================================================

@dataclass
class InstrumentSpec:
    """Specification for a trading instrument."""
    symbol: str
    exchange: str
    name: str
    token: str
    lot_size: int
    tick_size: Decimal
    multiplier: int  # Contract multiplier for value calculation
    margin_intraday: Decimal = Decimal("0.20")
    margin_carryforward: Decimal = Decimal("0.50")


# Instrument specifications
INSTRUMENTS: Dict[str, InstrumentSpec] = {
    "MCX:GOLD": InstrumentSpec(
        symbol="GOLD",
        exchange="MCX",
        name="Gold",
        token="234654",
        lot_size=1,
        tick_size=Decimal("1"),
        multiplier=100,  # 100 grams per lot
    ),
    "MCX:GOLDM": InstrumentSpec(
        symbol="GOLDM",
        exchange="MCX",
        name="Gold Mini",
        token="234655",
        lot_size=1,
        tick_size=Decimal("1"),
        multiplier=10,
    ),
    "MCX:SILVER": InstrumentSpec(
        symbol="SILVER",
        exchange="MCX",
        name="Silver",
        token="234656",
        lot_size=1,
        tick_size=Decimal("1"),
        multiplier=30,  # 30 kg per lot
    ),
    "MCX:SILVERM": InstrumentSpec(
        symbol="SILVERM",
        exchange="MCX",
        name="Silver Mini",
        token="234657",
        lot_size=1,
        tick_size=Decimal("1"),
        multiplier=5,
    ),
    "MCX:CRUDEOIL": InstrumentSpec(
        symbol="CRUDEOIL",
        exchange="MCX",
        name="Crude Oil",
        token="234658",
        lot_size=1,
        tick_size=Decimal("1"),
        multiplier=100,  # 100 barrels per lot
    ),
    "MCX:NATURALGAS": InstrumentSpec(
        symbol="NATURALGAS",
        exchange="MCX",
        name="Natural Gas",
        token="234659",
        lot_size=1,
        tick_size=Decimal("0.10"),
        multiplier=1250,
    ),
    "MCX:COPPER": InstrumentSpec(
        symbol="COPPER",
        exchange="MCX",
        name="Copper",
        token="234660",
        lot_size=1,
        tick_size=Decimal("0.05"),
        multiplier=2500,
    ),
}


def get_instrument(symbol: str) -> Optional[InstrumentSpec]:
    """Get instrument specification."""
    # Handle both "GOLD" and "MCX:GOLD" formats
    if ":" not in symbol:
        symbol = f"MCX:{symbol}"
    return INSTRUMENTS.get(symbol.upper())


# =============================================================================
# Position and Order Data Classes
# =============================================================================

@dataclass
class Position:
    """Represents an open trading position."""
    id: str
    user_id: str
    symbol: str
    exchange: str
    side: PositionSide
    quantity: int
    entry_price: Decimal
    current_price: Decimal
    position_type: PositionType
    stop_loss: Optional[Decimal] = None
    take_profit: Optional[Decimal] = None
    margin_used: Decimal = Decimal("0")
    created_at: datetime = field(default_factory=lambda: datetime.now(timezone.utc))
    updated_at: datetime = field(default_factory=lambda: datetime.now(timezone.utc))
    
    @property
    def pnl(self) -> Decimal:
        """Calculate unrealized P&L."""
        instrument = get_instrument(f"{self.exchange}:{self.symbol}")
        if not instrument:
            return Decimal("0")
        
        price_diff = self.current_price - self.entry_price
        if self.side == PositionSide.SHORT:
            price_diff = -price_diff
        
        return price_diff * self.quantity * instrument.multiplier
    
    @property
    def pnl_percent(self) -> Decimal:
        """Calculate P&L as percentage of investment."""
        investment = self.entry_price * self.quantity
        if investment == 0:
            return Decimal("0")
        return (self.pnl / investment) * 100
    
    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary for API response."""
        return {
            "id": self.id,
            "userId": self.user_id,
            "symbol": self.symbol,
            "exchange": self.exchange,
            "fullSymbol": f"{self.exchange}:{self.symbol}",
            "side": self.side.value,
            "quantity": self.quantity,
            "entryPrice": float(self.entry_price),
            "currentPrice": float(self.current_price),
            "positionType": self.position_type.value,
            "stopLoss": float(self.stop_loss) if self.stop_loss else None,
            "takeProfit": float(self.take_profit) if self.take_profit else None,
            "marginUsed": float(self.margin_used),
            "pnl": float(self.pnl),
            "pnlPercent": float(self.pnl_percent),
            "createdAt": self.created_at.isoformat(),
            "updatedAt": self.updated_at.isoformat(),
        }


@dataclass 
class Order:
    """Represents a trading order."""
    id: str
    user_id: str
    symbol: str
    exchange: str
    order_type: OrderType
    side: OrderSide
    quantity: int
    price: Decimal  # Limit/stop price (0 for market orders)
    status: OrderStatus
    position_type: PositionType
    stop_loss: Optional[Decimal] = None
    take_profit: Optional[Decimal] = None
    executed_price: Optional[Decimal] = None
    executed_quantity: int = 0
    position_id: Optional[str] = None
    rejection_reason: Optional[str] = None
    created_at: datetime = field(default_factory=lambda: datetime.now(timezone.utc))
    executed_at: Optional[datetime] = None
    
    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary for API response."""
        return {
            "id": self.id,
            "userId": self.user_id,
            "symbol": self.symbol,
            "exchange": self.exchange,
            "fullSymbol": f"{self.exchange}:{self.symbol}",
            "orderType": self.order_type.value,
            "side": self.side.value,
            "quantity": self.quantity,
            "price": float(self.price),
            "status": self.status.value,
            "positionType": self.position_type.value,
            "stopLoss": float(self.stop_loss) if self.stop_loss else None,
            "takeProfit": float(self.take_profit) if self.take_profit else None,
            "executedPrice": float(self.executed_price) if self.executed_price else None,
            "executedQuantity": self.executed_quantity,
            "positionId": self.position_id,
            "rejectionReason": self.rejection_reason,
            "createdAt": self.created_at.isoformat(),
            "executedAt": self.executed_at.isoformat() if self.executed_at else None,
        }


# =============================================================================
# Trading Engine
# =============================================================================

class TradingEngine:
    """
    Core trading engine for simulated trading.
    
    All trades are executed using POINTS (equivalent to deposited INR).
    Market prices are real from AngelOne, but no actual trading occurs.
    
    Features:
    - Order placement and execution
    - Position management
    - Real-time P&L calculation
    - Margin management
    - Stop-loss/Take-profit automation
    - Intraday auto-square-off
    """
    
    def __init__(self):
        self._positions: Dict[str, Dict[str, Position]] = {}  # user_id -> position_id -> Position
        self._pending_orders: Dict[str, Dict[str, Order]] = {}  # user_id -> order_id -> Order
        self._sl_tp_monitor_task: Optional[asyncio.Task] = None
        self._intraday_monitor_task: Optional[asyncio.Task] = None
        self._lock = asyncio.Lock()
    
    async def start(self):
        """Start the trading engine background tasks."""
        # Register for price updates
        market_data_manager = get_market_data_manager()
        market_data_manager.register_price_callback(self._on_price_update)
        
        # Start SL/TP monitoring
        self._sl_tp_monitor_task = asyncio.create_task(self._monitor_stop_loss_take_profit())
        
        # Start intraday monitoring
        self._intraday_monitor_task = asyncio.create_task(self._monitor_intraday_positions())
        
        logger.info("Trading engine started")
    
    async def stop(self):
        """Stop the trading engine."""
        if self._sl_tp_monitor_task:
            self._sl_tp_monitor_task.cancel()
        if self._intraday_monitor_task:
            self._intraday_monitor_task.cancel()
        
        logger.info("Trading engine stopped")
    
    # -------------------------------------------------------------------------
    # Order Placement
    # -------------------------------------------------------------------------
    
    async def place_order(
        self,
        user_id: str,
        symbol: str,
        order_type: OrderType,
        side: OrderSide,
        quantity: int,
        price: Decimal = Decimal("0"),
        position_type: PositionType = PositionType.INTRADAY,
        stop_loss: Optional[Decimal] = None,
        take_profit: Optional[Decimal] = None
    ) -> Order:
        """
        Place a new trading order.
        
        For MARKET orders: Executes immediately at current market price.
        For LIMIT orders: Waits for price to reach the specified level.
        For STOP orders: Triggers when price reaches stop level.
        
        Args:
            user_id: The user placing the order
            symbol: Trading symbol (e.g., "GOLD" or "MCX:GOLD")
            order_type: Type of order
            side: BUY or SELL
            quantity: Number of lots
            price: Limit/stop price (not used for MARKET orders)
            position_type: INTRADAY or CARRY_FORWARD
            stop_loss: Optional stop-loss price
            take_profit: Optional take-profit price
            
        Returns:
            The created order
            
        Raises:
            ValueError: If validation fails
        """
        # Normalize symbol
        if ":" not in symbol:
            symbol = f"MCX:{symbol}"
        
        parts = symbol.split(":")
        exchange = parts[0]
        symbol_name = parts[1]
        
        # Validate instrument
        instrument = get_instrument(symbol)
        if not instrument:
            raise ValueError(f"Unknown instrument: {symbol}")
        
        # Validate quantity
        if quantity < instrument.lot_size:
            raise ValueError(f"Minimum quantity is {instrument.lot_size} lot(s)")
        
        # Get current market price
        market_data_manager = get_market_data_manager()
        current_price = market_data_manager.get_latest_price(symbol)
        
        if current_price is None:
            # Fallback to stored price or raise error
            raise ValueError("Market data not available. Please try again.")
        
        current_price = Decimal(str(current_price))
        
        # Calculate required margin
        execution_price = price if order_type != OrderType.MARKET else current_price
        margin_rate = MARGIN_REQUIREMENTS[position_type]
        position_value = execution_price * quantity * instrument.multiplier
        required_margin = position_value * margin_rate
        
        # Check user's available balance (points)
        user_balance = await self._get_user_balance(user_id)
        used_margin = await self._get_user_used_margin(user_id)
        available_margin = user_balance - used_margin
        
        # Create the order
        order = Order(
            id=str(uuid.uuid4()),
            user_id=user_id,
            symbol=symbol_name,
            exchange=exchange,
            order_type=order_type,
            side=side,
            quantity=quantity,
            price=price if order_type != OrderType.MARKET else Decimal("0"),
            status=OrderStatus.PENDING,
            position_type=position_type,
            stop_loss=stop_loss,
            take_profit=take_profit,
        )
        
        # Check margin
        if available_margin < required_margin:
            order.status = OrderStatus.REJECTED
            order.rejection_reason = f"Insufficient margin. Required: {required_margin:.2f}, Available: {available_margin:.2f}"
            await self._save_order(order)
            return order
        
        # Execute market orders immediately
        if order_type == OrderType.MARKET:
            order = await self._execute_order(order, current_price)
        else:
            # Store as pending order for limit/stop orders
            order.status = OrderStatus.OPEN
            async with self._lock:
                if user_id not in self._pending_orders:
                    self._pending_orders[user_id] = {}
                self._pending_orders[user_id][order.id] = order
        
        # Save order to database
        await self._save_order(order)
        
        # Send WebSocket notification
        connection_manager = get_connection_manager()
        await connection_manager.send_to_user(user_id, {
            "type": "order_update",
            "data": order.to_dict()
        })
        
        return order
    
    async def _execute_order(self, order: Order, execution_price: Decimal) -> Order:
        """Execute an order at the given price."""
        instrument = get_instrument(f"{order.exchange}:{order.symbol}")
        if not instrument:
            order.status = OrderStatus.REJECTED
            order.rejection_reason = "Instrument not found"
            return order
        
        # Calculate margin
        margin_rate = MARGIN_REQUIREMENTS[order.position_type]
        position_value = execution_price * order.quantity * instrument.multiplier
        margin_required = position_value * margin_rate
        
        # Check margin again (in case of limit orders)
        user_balance = await self._get_user_balance(order.user_id)
        used_margin = await self._get_user_used_margin(order.user_id)
        available_margin = user_balance - used_margin
        
        if available_margin < margin_required:
            order.status = OrderStatus.REJECTED
            order.rejection_reason = "Insufficient margin at execution"
            return order
        
        # Check for existing position in the same symbol
        existing_position = await self._get_user_position_for_symbol(
            order.user_id, 
            f"{order.exchange}:{order.symbol}"
        )
        
        if existing_position:
            # Handle position modification (add to position or close)
            order = await self._handle_existing_position(order, existing_position, execution_price)
        else:
            # Create new position
            position = Position(
                id=str(uuid.uuid4()),
                user_id=order.user_id,
                symbol=order.symbol,
                exchange=order.exchange,
                side=PositionSide.LONG if order.side == OrderSide.BUY else PositionSide.SHORT,
                quantity=order.quantity,
                entry_price=execution_price,
                current_price=execution_price,
                position_type=order.position_type,
                stop_loss=order.stop_loss,
                take_profit=order.take_profit,
                margin_used=margin_required,
            )
            
            # Store position
            async with self._lock:
                if order.user_id not in self._positions:
                    self._positions[order.user_id] = {}
                self._positions[order.user_id][position.id] = position
            
            # Save to database
            await self._save_position(position)
            
            order.position_id = position.id
        
        # Update order status
        order.status = OrderStatus.EXECUTED
        order.executed_price = execution_price
        order.executed_quantity = order.quantity
        order.executed_at = datetime.now(timezone.utc)
        
        # Remove from pending orders if it was there
        async with self._lock:
            if order.user_id in self._pending_orders:
                self._pending_orders[order.user_id].pop(order.id, None)
        
        return order
    
    async def _handle_existing_position(
        self, 
        order: Order, 
        position: Position, 
        execution_price: Decimal
    ) -> Order:
        """Handle order when there's an existing position."""
        instrument = get_instrument(f"{order.exchange}:{order.symbol}")
        
        # Check if it's same direction (add to position) or opposite (reduce/close)
        order_is_long = order.side == OrderSide.BUY
        position_is_long = position.side == PositionSide.LONG
        
        if order_is_long == position_is_long:
            # Same direction - add to position (averaging)
            total_quantity = position.quantity + order.quantity
            total_value = (position.entry_price * position.quantity) + (execution_price * order.quantity)
            new_avg_price = total_value / total_quantity
            
            # Calculate additional margin needed
            margin_rate = MARGIN_REQUIREMENTS[order.position_type]
            additional_margin = execution_price * order.quantity * instrument.multiplier * margin_rate
            
            position.quantity = total_quantity
            position.entry_price = new_avg_price
            position.margin_used += additional_margin
            position.updated_at = datetime.now(timezone.utc)
            
            await self._save_position(position)
            order.position_id = position.id
            
        else:
            # Opposite direction - reduce or close position
            if order.quantity >= position.quantity:
                # Close position completely
                pnl = await self._close_position(
                    position.id, 
                    order.user_id, 
                    execution_price
                )
                order.position_id = position.id
                
                # If order quantity is more, open a new position for remaining
                remaining = order.quantity - position.quantity
                if remaining > 0:
                    new_position = Position(
                        id=str(uuid.uuid4()),
                        user_id=order.user_id,
                        symbol=order.symbol,
                        exchange=order.exchange,
                        side=PositionSide.LONG if order.side == OrderSide.BUY else PositionSide.SHORT,
                        quantity=remaining,
                        entry_price=execution_price,
                        current_price=execution_price,
                        position_type=order.position_type,
                        stop_loss=order.stop_loss,
                        take_profit=order.take_profit,
                        margin_used=execution_price * remaining * instrument.multiplier * MARGIN_REQUIREMENTS[order.position_type],
                    )
                    
                    async with self._lock:
                        if order.user_id not in self._positions:
                            self._positions[order.user_id] = {}
                        self._positions[order.user_id][new_position.id] = new_position
                    
                    await self._save_position(new_position)
            else:
                # Partial close - reduce position quantity
                pnl = self._calculate_pnl(
                    position.side,
                    position.entry_price,
                    execution_price,
                    order.quantity,
                    instrument.multiplier
                )
                
                # Credit/debit P&L to user's balance
                await self._adjust_user_balance(order.user_id, pnl, f"Partial close: {order.symbol}")
                
                # Reduce position
                released_margin = (order.quantity / position.quantity) * position.margin_used
                position.quantity -= order.quantity
                position.margin_used -= released_margin
                position.updated_at = datetime.now(timezone.utc)
                
                await self._save_position(position)
                order.position_id = position.id
        
        return order
    
    # -------------------------------------------------------------------------
    # Position Management
    # -------------------------------------------------------------------------
    
    async def close_position(
        self, 
        position_id: str, 
        user_id: str, 
        closing_price: Optional[Decimal] = None
    ) -> Dict[str, Any]:
        """
        Close a position.
        
        Args:
            position_id: ID of the position to close
            user_id: ID of the user (for verification)
            closing_price: Optional specific price to close at
            
        Returns:
            Dict with pnl, closed_at, etc.
        """
        position = await self._get_position(position_id, user_id)
        if not position:
            raise ValueError("Position not found")
        
        # Get closing price
        if closing_price is None:
            market_data_manager = get_market_data_manager()
            price = market_data_manager.get_latest_price(f"{position.exchange}:{position.symbol}")
            if price is None:
                raise ValueError("Market price not available")
            closing_price = Decimal(str(price))
        
        pnl = await self._close_position(position_id, user_id, closing_price)
        
        return {
            "positionId": position_id,
            "pnl": float(pnl),
            "closingPrice": float(closing_price),
            "closedAt": datetime.now(timezone.utc).isoformat()
        }
    
    async def _close_position(
        self, 
        position_id: str, 
        user_id: str, 
        closing_price: Decimal
    ) -> Decimal:
        """Internal method to close a position."""
        position = await self._get_position(position_id, user_id)
        if not position:
            return Decimal("0")
        
        instrument = get_instrument(f"{position.exchange}:{position.symbol}")
        if not instrument:
            return Decimal("0")
        
        # Calculate P&L
        pnl = self._calculate_pnl(
            position.side,
            position.entry_price,
            closing_price,
            position.quantity,
            instrument.multiplier
        )
        
        # Credit/debit P&L to user's balance
        await self._adjust_user_balance(user_id, pnl, f"Close position: {position.symbol}")
        
        # Release margin
        released_margin = position.margin_used
        
        # Save to order history
        await self._save_position_to_history(position, closing_price, pnl)
        
        # Remove position
        async with self._lock:
            if user_id in self._positions:
                self._positions[user_id].pop(position_id, None)
        
        # Delete from database
        db = get_database()
        await db.positions.delete_one({"id": position_id})
        
        # Send WebSocket notification
        connection_manager = get_connection_manager()
        await connection_manager.send_to_user(user_id, {
            "type": "position_closed",
            "data": {
                "positionId": position_id,
                "symbol": f"{position.exchange}:{position.symbol}",
                "pnl": float(pnl),
                "closingPrice": float(closing_price),
            }
        })
        
        logger.info(f"Position {position_id} closed. P&L: {pnl}")
        
        return pnl
    
    async def close_all_positions(
        self, 
        user_id: str, 
        filter_type: Optional[str] = None
    ) -> Dict[str, Any]:
        """
        Close all positions for a user.
        
        Args:
            user_id: User ID
            filter_type: Optional filter - "profit", "loss", or None for all
            
        Returns:
            Summary of closed positions
        """
        positions = await self.get_user_positions(user_id)
        
        closed_count = 0
        total_pnl = Decimal("0")
        
        for position in positions:
            # Apply filter
            if filter_type == "profit" and position.pnl <= 0:
                continue
            if filter_type == "loss" and position.pnl >= 0:
                continue
            
            try:
                pnl = await self._close_position(position.id, user_id, position.current_price)
                total_pnl += pnl
                closed_count += 1
            except Exception as e:
                logger.error(f"Failed to close position {position.id}: {e}")
        
        return {
            "closedCount": closed_count,
            "totalPnl": float(total_pnl)
        }
    
    async def get_user_positions(self, user_id: str) -> List[Position]:
        """Get all open positions for a user."""
        # First check in-memory cache
        if user_id in self._positions:
            positions = list(self._positions[user_id].values())
        else:
            # Load from database
            db = get_database()
            position_docs = await db.positions.find({"user_id": user_id}).to_list(1000)
            positions = []
            for doc in position_docs:
                position = self._doc_to_position(doc)
                if position:
                    positions.append(position)
            
            # Cache them
            async with self._lock:
                self._positions[user_id] = {p.id: p for p in positions}
        
        # Update current prices
        market_data_manager = get_market_data_manager()
        for position in positions:
            symbol = f"{position.exchange}:{position.symbol}"
            current_price = market_data_manager.get_latest_price(symbol)
            if current_price:
                position.current_price = Decimal(str(current_price))
        
        return positions
    
    async def get_positions_summary(self, user_id: str) -> Dict[str, Any]:
        """Get summary of all positions for a user."""
        positions = await self.get_user_positions(user_id)
        
        total_pnl = sum(p.pnl for p in positions)
        total_margin = sum(p.margin_used for p in positions)
        
        return {
            "totalPositions": len(positions),
            "totalPnl": float(total_pnl),
            "totalMarginUsed": float(total_margin),
            "positions": [p.to_dict() for p in positions]
        }
    
    # -------------------------------------------------------------------------
    # Price Update Handler
    # -------------------------------------------------------------------------
    
    def _on_price_update(self, tick: MarketTick):
        """Handle price updates from market data."""
        symbol = f"{tick.exchange}:{tick.token}"
        current_price = Decimal(str(tick.ltp))
        
        # Update all positions with this symbol
        asyncio.create_task(self._update_positions_for_symbol(symbol, current_price))
    
    async def _update_positions_for_symbol(self, symbol: str, current_price: Decimal):
        """Update all positions for a symbol with new price."""
        connection_manager = get_connection_manager()
        
        for user_id, positions in self._positions.items():
            for position in positions.values():
                if f"{position.exchange}:{position.symbol}" == symbol:
                    old_pnl = position.pnl
                    position.current_price = current_price
                    position.updated_at = datetime.now(timezone.utc)
                    
                    # Send P&L update to user if significant change
                    if abs(position.pnl - old_pnl) >= Decimal("1"):
                        await connection_manager.send_to_user(user_id, {
                            "type": "position_update",
                            "data": position.to_dict()
                        })
    
    # -------------------------------------------------------------------------
    # Stop-Loss / Take-Profit Monitoring
    # -------------------------------------------------------------------------
    
    async def _monitor_stop_loss_take_profit(self):
        """Background task to monitor SL/TP levels."""
        while True:
            try:
                await asyncio.sleep(1)  # Check every second
                
                for user_id, positions in list(self._positions.items()):
                    for position in list(positions.values()):
                        if not position.stop_loss and not position.take_profit:
                            continue
                        
                        triggered = False
                        trigger_reason = ""
                        
                        if position.stop_loss:
                            if position.side == PositionSide.LONG:
                                if position.current_price <= position.stop_loss:
                                    triggered = True
                                    trigger_reason = "stop_loss"
                            else:
                                if position.current_price >= position.stop_loss:
                                    triggered = True
                                    trigger_reason = "stop_loss"
                        
                        if not triggered and position.take_profit:
                            if position.side == PositionSide.LONG:
                                if position.current_price >= position.take_profit:
                                    triggered = True
                                    trigger_reason = "take_profit"
                            else:
                                if position.current_price <= position.take_profit:
                                    triggered = True
                                    trigger_reason = "take_profit"
                        
                        if triggered:
                            logger.info(f"SL/TP triggered for position {position.id}: {trigger_reason}")
                            try:
                                await self._close_position(
                                    position.id,
                                    user_id,
                                    position.current_price
                                )
                            except Exception as e:
                                logger.error(f"Failed to close position on SL/TP: {e}")
                                
            except asyncio.CancelledError:
                break
            except Exception as e:
                logger.error(f"Error in SL/TP monitor: {e}")
                await asyncio.sleep(5)
    
    async def _monitor_intraday_positions(self):
        """Background task to auto-close intraday positions before market close."""
        while True:
            try:
                await asyncio.sleep(60)  # Check every minute
                
                # Get current IST time
                ist = timezone(timedelta(hours=5, minutes=30))
                now = datetime.now(ist).time()
                
                # Check if it's near intraday cutoff
                if now >= MCX_INTRADAY_CUTOFF and now < MCX_MARKET_CLOSE:
                    for user_id, positions in list(self._positions.items()):
                        for position in list(positions.values()):
                            if position.position_type == PositionType.INTRADAY:
                                logger.info(f"Auto-closing intraday position {position.id}")
                                try:
                                    await self._close_position(
                                        position.id,
                                        user_id,
                                        position.current_price
                                    )
                                except Exception as e:
                                    logger.error(f"Failed to auto-close intraday position: {e}")
                                    
            except asyncio.CancelledError:
                break
            except Exception as e:
                logger.error(f"Error in intraday monitor: {e}")
                await asyncio.sleep(60)
    
    # -------------------------------------------------------------------------
    # Helper Methods
    # -------------------------------------------------------------------------
    
    @staticmethod
    def _calculate_pnl(
        side: PositionSide,
        entry_price: Decimal,
        exit_price: Decimal,
        quantity: int,
        multiplier: int
    ) -> Decimal:
        """Calculate P&L for a position."""
        price_diff = exit_price - entry_price
        if side == PositionSide.SHORT:
            price_diff = -price_diff
        return price_diff * quantity * multiplier
    
    async def _get_user_balance(self, user_id: str) -> Decimal:
        """Get user's wallet balance (points)."""
        response = supabase.table("user_profiles").select(
            "wallet_balance"
        ).eq("id", user_id).single().execute()
        
        if response.data:
            return Decimal(str(response.data["wallet_balance"]))
        return Decimal("0")
    
    async def _get_user_used_margin(self, user_id: str) -> Decimal:
        """Calculate total margin used by user's positions."""
        positions = await self.get_user_positions(user_id)
        return sum(p.margin_used for p in positions)
    
    async def _get_position(self, position_id: str, user_id: str) -> Optional[Position]:
        """Get a specific position."""
        if user_id in self._positions and position_id in self._positions[user_id]:
            return self._positions[user_id][position_id]
        
        # Load from database
        db = get_database()
        doc = await db.positions.find_one({"id": position_id, "user_id": user_id})
        if doc:
            return self._doc_to_position(doc)
        return None
    
    async def _get_user_position_for_symbol(
        self, 
        user_id: str, 
        symbol: str
    ) -> Optional[Position]:
        """Get user's position for a specific symbol."""
        parts = symbol.split(":")
        exchange = parts[0]
        symbol_name = parts[1]
        
        positions = await self.get_user_positions(user_id)
        for position in positions:
            if position.exchange == exchange and position.symbol == symbol_name:
                return position
        return None
    
    async def _adjust_user_balance(self, user_id: str, amount: Decimal, description: str):
        """Adjust user's wallet balance (add/subtract points)."""
        # Get current balance
        current_balance = await self._get_user_balance(user_id)
        new_balance = current_balance + amount
        
        # Prevent negative balance
        if new_balance < 0:
            raise ValueError("Insufficient balance")
        
        # Update balance
        supabase.table("user_profiles").update({
            "wallet_balance": float(new_balance)
        }).eq("id", user_id).execute()
        
        # Create transaction record
        transaction_type = "trade_sell" if amount > 0 else "trade_buy"
        supabase.table("wallet_transactions").insert({
            "user_id": user_id,
            "transaction_type": transaction_type,
            "amount": float(amount),
            "balance_before": float(current_balance),
            "balance_after": float(new_balance),
            "description": description,
            "created_by": user_id
        }).execute()
    
    async def _save_order(self, order: Order):
        """Save order to database."""
        db = get_database()
        order_dict = order.to_dict()
        order_dict["created_at"] = order.created_at.isoformat()
        if order.executed_at:
            order_dict["executed_at"] = order.executed_at.isoformat()
        
        await db.orders.update_one(
            {"id": order.id},
            {"$set": order_dict},
            upsert=True
        )
    
    async def _save_position(self, position: Position):
        """Save position to database."""
        db = get_database()
        position_dict = position.to_dict()
        position_dict["created_at"] = position.created_at.isoformat()
        position_dict["updated_at"] = position.updated_at.isoformat()
        position_dict["side"] = position.side.value
        position_dict["position_type"] = position.position_type.value
        
        await db.positions.update_one(
            {"id": position.id},
            {"$set": position_dict},
            upsert=True
        )
    
    async def _save_position_to_history(
        self, 
        position: Position, 
        closing_price: Decimal, 
        pnl: Decimal
    ):
        """Save closed position to history."""
        db = get_database()
        history_entry = {
            "id": position.id,
            "user_id": position.user_id,
            "symbol": position.symbol,
            "exchange": position.exchange,
            "side": position.side.value,
            "quantity": position.quantity,
            "entry_price": float(position.entry_price),
            "exit_price": float(closing_price),
            "pnl": float(pnl),
            "pnl_percent": float((pnl / (position.entry_price * position.quantity)) * 100),
            "position_type": position.position_type.value,
            "stop_loss": float(position.stop_loss) if position.stop_loss else None,
            "take_profit": float(position.take_profit) if position.take_profit else None,
            "opened_at": position.created_at.isoformat(),
            "closed_at": datetime.now(timezone.utc).isoformat()
        }
        
        await db.order_history.insert_one(history_entry)
    
    def _doc_to_position(self, doc: Dict) -> Optional[Position]:
        """Convert database document to Position object."""
        try:
            return Position(
                id=doc["id"],
                user_id=doc["user_id"],
                symbol=doc["symbol"],
                exchange=doc["exchange"],
                side=PositionSide(doc["side"]),
                quantity=doc["quantity"],
                entry_price=Decimal(str(doc["entry_price"])),
                current_price=Decimal(str(doc.get("current_price", doc["entry_price"]))),
                position_type=PositionType(doc["position_type"]),
                stop_loss=Decimal(str(doc["stop_loss"])) if doc.get("stop_loss") else None,
                take_profit=Decimal(str(doc["take_profit"])) if doc.get("take_profit") else None,
                margin_used=Decimal(str(doc.get("margin_used", "0"))),
                created_at=datetime.fromisoformat(doc["created_at"]) if isinstance(doc["created_at"], str) else doc["created_at"],
                updated_at=datetime.fromisoformat(doc.get("updated_at", doc["created_at"])) if isinstance(doc.get("updated_at", doc["created_at"]), str) else doc.get("updated_at", doc["created_at"]),
            )
        except Exception as e:
            logger.error(f"Error converting document to Position: {e}")
            return None


# =============================================================================
# Singleton Instance
# =============================================================================

_trading_engine: Optional[TradingEngine] = None


def get_trading_engine() -> TradingEngine:
    """Get or create TradingEngine instance."""
    global _trading_engine
    if _trading_engine is None:
        _trading_engine = TradingEngine()
    return _trading_engine


async def start_trading_engine():
    """Start the trading engine."""
    engine = get_trading_engine()
    await engine.start()


async def stop_trading_engine():
    """Stop the trading engine."""
    global _trading_engine
    if _trading_engine:
        await _trading_engine.stop()
        _trading_engine = None
