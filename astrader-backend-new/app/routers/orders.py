"""
Order management endpoints using the Trading Engine.

All orders are simulated - executed using points with real market prices.
"""

from datetime import datetime, timezone
from decimal import Decimal
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, Field

from app.core.auth import get_current_active_user
from app.core.mongodb import get_database
from app.core.trading_engine import (
    get_trading_engine,
    OrderType,
    OrderSide,
    PositionType,
    OrderStatus,
)

router = APIRouter(prefix="/orders", tags=["Orders"])


# =============================================================================
# Request/Response Models
# =============================================================================

class OrderCreateRequest(BaseModel):
    """Request to create a new order."""
    symbol: str = Field(..., description="Trading symbol (e.g., GOLD or MCX:GOLD)")
    order_type: str = Field("MARKET", description="Order type: MARKET, LIMIT, STOP")
    side: str = Field(..., description="Order side: BUY or SELL")
    quantity: int = Field(..., gt=0, description="Number of lots")
    price: float = Field(0, ge=0, description="Limit/stop price (for LIMIT/STOP orders)")
    position_type: str = Field("INTRADAY", description="Position type: INTRADAY or CARRY_FORWARD")
    stop_loss: Optional[float] = Field(None, ge=0, description="Stop-loss price")
    take_profit: Optional[float] = Field(None, ge=0, description="Take-profit price")


class OrderResponse(BaseModel):
    """Order response."""
    id: str
    userId: str
    symbol: str
    exchange: str
    fullSymbol: str
    orderType: str
    side: str
    quantity: int
    price: float
    status: str
    positionType: str
    stopLoss: Optional[float]
    takeProfit: Optional[float]
    executedPrice: Optional[float]
    executedQuantity: int
    positionId: Optional[str]
    rejectionReason: Optional[str]
    createdAt: str
    executedAt: Optional[str]


# =============================================================================
# Endpoints
# =============================================================================

@router.post("/", response_model=OrderResponse)
async def place_order(
    order_data: OrderCreateRequest,
    current_user: dict = Depends(get_current_active_user)
):
    """
    Place a new trading order.
    
    **Order Types:**
    - `MARKET`: Execute immediately at current market price
    - `LIMIT`: Execute when price reaches specified level
    - `STOP`: Trigger when price reaches stop level
    
    **Position Types:**
    - `INTRADAY`: 20% margin, auto-closes before market close
    - `CARRY_FORWARD`: 50% margin, holds overnight
    
    **Important:**
    - All trades use POINTS (deposited INR equivalent)
    - Prices are real market prices from AngelOne
    - No real money is traded
    """
    try:
        # Parse enums
        order_type = OrderType(order_data.order_type.upper())
        side = OrderSide(order_data.side.upper())
        position_type = PositionType(order_data.position_type.upper())
    except ValueError as e:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Invalid enum value: {e}"
        )
    
    trading_engine = get_trading_engine()
    
    try:
        order = await trading_engine.place_order(
            user_id=current_user["id"],
            symbol=order_data.symbol,
            order_type=order_type,
            side=side,
            quantity=order_data.quantity,
            price=Decimal(str(order_data.price)),
            position_type=position_type,
            stop_loss=Decimal(str(order_data.stop_loss)) if order_data.stop_loss else None,
            take_profit=Decimal(str(order_data.take_profit)) if order_data.take_profit else None,
        )
        
        return order.to_dict()
        
    except ValueError as e:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(e)
        )
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Order placement failed: {str(e)}"
        )


@router.get("/")
async def get_orders(
    status_filter: Optional[str] = Query(None, alias="status", description="Filter by status"),
    limit: int = Query(50, ge=1, le=500, description="Maximum orders to return"),
    current_user: dict = Depends(get_current_active_user)
):
    """
    Get user's orders.
    
    **Status filters:**
    - `PENDING`: Orders waiting to be executed
    - `OPEN`: Limit/stop orders waiting for trigger
    - `EXECUTED`: Successfully executed orders
    - `CANCELLED`: Cancelled orders
    - `REJECTED`: Rejected orders (e.g., insufficient margin)
    """
    db = get_database()
    
    query = {"user_id": current_user["id"]}
    if status_filter:
        query["status"] = status_filter.upper()
    
    orders = await db.orders.find(
        query, {"_id": 0}
    ).sort("created_at", -1).limit(limit).to_list(limit)
    
    return orders


@router.get("/{order_id}")
async def get_order(
    order_id: str,
    current_user: dict = Depends(get_current_active_user)
):
    """Get a specific order by ID."""
    db = get_database()
    
    order = await db.orders.find_one({
        "id": order_id,
        "user_id": current_user["id"]
    }, {"_id": 0})
    
    if not order:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Order not found"
        )
    
    return order


@router.delete("/{order_id}")
async def cancel_order(
    order_id: str,
    current_user: dict = Depends(get_current_active_user)
):
    """
    Cancel a pending or open order.
    
    Only orders with status `PENDING` or `OPEN` can be cancelled.
    """
    db = get_database()
    
    order = await db.orders.find_one({
        "id": order_id,
        "user_id": current_user["id"]
    })
    
    if not order:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Order not found"
        )
    
    if order["status"] not in ["PENDING", "OPEN"]:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Cannot cancel order with status: {order['status']}"
        )
    
    await db.orders.update_one(
        {"id": order_id},
        {"$set": {
            "status": "CANCELLED",
            "updated_at": datetime.now(timezone.utc).isoformat()
        }}
    )
    
    return {
        "success": True,
        "message": "Order cancelled",
        "orderId": order_id
    }


@router.get("/history/all")
async def get_order_history(
    limit: int = Query(100, ge=1, le=1000, description="Maximum orders to return"),
    current_user: dict = Depends(get_current_active_user)
):
    """Get complete order history including closed positions."""
    db = get_database()
    
    # Get orders
    orders = await db.orders.find(
        {"user_id": current_user["id"]},
        {"_id": 0}
    ).sort("created_at", -1).limit(limit).to_list(limit)
    
    # Get closed positions from history
    history = await db.order_history.find(
        {"user_id": current_user["id"]},
        {"_id": 0}
    ).sort("closed_at", -1).limit(limit).to_list(limit)
    
    return {
        "orders": orders,
        "closedPositions": history
    }
