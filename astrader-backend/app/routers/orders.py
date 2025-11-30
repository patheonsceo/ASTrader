"""
Order management endpoints.
"""

from datetime import datetime, timezone
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status

from app.core.auth import get_current_active_user
from app.core.market import calculate_margin, get_market_price
from app.core.mongodb import get_database
from app.models.trading import Order, OrderCreate, Position

router = APIRouter(prefix="/orders", tags=["Orders"])


@router.post("/")
async def place_order(
    order_data: OrderCreate,
    current_user: dict = Depends(get_current_active_user)
):
    """Place a new trading order."""
    db = get_database()

    # Get current market price
    current_price = get_market_price(order_data.symbol)
    if current_price == 0:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Invalid symbol"
        )

    # Calculate required margin
    required_margin = calculate_margin(
        order_data.symbol,
        order_data.quantity,
        current_price,
        order_data.position_type
    )

    # Check user's available balance (from Supabase)
    # For now, we'll use a simplified check
    # In production, you'd query the user's wallet_balance from Supabase

    # Create order
    order = Order(
        user_id=current_user["id"],
        symbol=order_data.symbol,
        order_type=order_data.order_type,
        side=order_data.side,
        quantity=order_data.quantity,
        price=order_data.price,
        stop_loss=order_data.stop_loss,
        take_profit=order_data.take_profit,
        position_type=order_data.position_type
    )

    # Execute market order immediately
    if order_data.order_type == "MARKET":
        order.status = "EXECUTED"
        order.executed_price = current_price
        order.executed_at = datetime.now(timezone.utc)

        # Create position
        position = Position(
            user_id=current_user["id"],
            symbol=order_data.symbol,
            side=order_data.side,
            quantity=order_data.quantity,
            entry_price=current_price,
            current_price=current_price,
            position_type=order_data.position_type,
            stop_loss=order_data.stop_loss,
            take_profit=order_data.take_profit
        )

        position_dict = position.model_dump()
        position_dict['created_at'] = position_dict['created_at'].isoformat()
        await db.positions.insert_one(position_dict)

    # Save order
    order_dict = order.model_dump()
    order_dict['created_at'] = order_dict['created_at'].isoformat()
    if order_dict.get('executed_at'):
        order_dict['executed_at'] = order_dict['executed_at'].isoformat()

    await db.orders.insert_one(order_dict)

    return {
        "success": True,
        "order_id": order.id,
        "status": order.status,
        "executed_price": order.executed_price
    }


@router.get("/")
async def get_orders(
    status_filter: Optional[str] = Query(None, alias="status"),
    current_user: dict = Depends(get_current_active_user)
):
    """Get user's orders."""
    db = get_database()

    query = {"user_id": current_user["id"]}
    if status_filter:
        query["status"] = status_filter

    orders = await db.orders.find(
        query, {"_id": 0}
    ).sort("created_at", -1).to_list(1000)

    return orders


@router.get("/{order_id}")
async def get_order(
    order_id: str,
    current_user: dict = Depends(get_current_active_user)
):
    """Get a specific order."""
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
    """Cancel a pending order."""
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

    if order["status"] != "PENDING":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Only pending orders can be cancelled"
        )

    await db.orders.update_one(
        {"id": order_id},
        {"$set": {"status": "CANCELLED"}}
    )

    return {"success": True, "message": "Order cancelled"}
