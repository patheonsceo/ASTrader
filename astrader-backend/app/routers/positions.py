"""
Position management endpoints.
"""

from datetime import datetime, timezone
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status

from app.core.auth import get_current_active_user
from app.core.market import calculate_margin, get_market_price
from app.core.mongodb import get_database

router = APIRouter(prefix="/positions", tags=["Positions"])


@router.get("/")
async def get_positions(current_user: dict = Depends(get_current_active_user)):
    """Get user's open positions with updated P&L."""
    db = get_database()

    positions = await db.positions.find(
        {"user_id": current_user["id"]}, {"_id": 0}
    ).to_list(1000)

    # Update P&L for each position
    for position in positions:
        current_price = get_market_price(position["symbol"])
        position["current_price"] = current_price

        if position["side"] == "BUY":
            pnl = (current_price - position["entry_price"]) * position["quantity"]
        else:
            pnl = (position["entry_price"] - current_price) * position["quantity"]

        position["pnl"] = round(pnl, 2)
        position["pnl_percent"] = round(
            (pnl / (position["entry_price"] * position["quantity"])) * 100, 2
        )

    return positions


@router.post("/{position_id}/close")
async def close_position(
    position_id: str,
    current_user: dict = Depends(get_current_active_user)
):
    """Close a specific position."""
    db = get_database()

    position = await db.positions.find_one({
        "id": position_id,
        "user_id": current_user["id"]
    })

    if not position:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Position not found"
        )

    # Calculate final P&L
    current_price = get_market_price(position["symbol"])
    if position["side"] == "BUY":
        pnl = (current_price - position["entry_price"]) * position["quantity"]
    else:
        pnl = (position["entry_price"] - current_price) * position["quantity"]

    # Save to order_history before deleting
    history_entry = {
        "id": position["id"],
        "user_id": position["user_id"],
        "symbol": position["symbol"],
        "side": position["side"],
        "quantity": position["quantity"],
        "entry_price": position["entry_price"],
        "exit_price": current_price,
        "pnl": round(pnl, 2),
        "pnl_percent": round((pnl / (position["entry_price"] * position["quantity"])) * 100, 2),
        "position_type": position.get("position_type", "INTRADAY"),
        "stop_loss": position.get("stop_loss"),
        "take_profit": position.get("take_profit"),
        "opened_at": position.get("created_at"),
        "closed_at": datetime.now(timezone.utc).isoformat()
    }
    await db.order_history.insert_one(history_entry)

    # Delete position
    await db.positions.delete_one({"id": position_id})

    return {
        "success": True,
        "pnl": round(pnl, 2),
        "closed_at_price": current_price
    }


@router.post("/close-all")
async def close_all_positions(
    type_filter: Optional[str] = Query(
        None, alias="type",
        description="Filter: 'all', 'profit', or 'loss'"
    ),
    current_user: dict = Depends(get_current_active_user)
):
    """Close all positions, optionally filtered by profit/loss."""
    db = get_database()

    positions = await db.positions.find(
        {"user_id": current_user["id"]}
    ).to_list(1000)

    closed_count = 0
    total_pnl = 0.0

    for position in positions:
        current_price = get_market_price(position["symbol"])

        if position["side"] == "BUY":
            pnl = (current_price - position["entry_price"]) * position["quantity"]
        else:
            pnl = (position["entry_price"] - current_price) * position["quantity"]

        # Apply filter
        if type_filter == "profit" and pnl <= 0:
            continue
        if type_filter == "loss" and pnl >= 0:
            continue

        # Save to order_history
        history_entry = {
            "id": position["id"],
            "user_id": position["user_id"],
            "symbol": position["symbol"],
            "side": position["side"],
            "quantity": position["quantity"],
            "entry_price": position["entry_price"],
            "exit_price": current_price,
            "pnl": round(pnl, 2),
            "pnl_percent": round((pnl / (position["entry_price"] * position["quantity"])) * 100, 2),
            "position_type": position.get("position_type", "INTRADAY"),
            "stop_loss": position.get("stop_loss"),
            "take_profit": position.get("take_profit"),
            "opened_at": position.get("created_at"),
            "closed_at": datetime.now(timezone.utc).isoformat()
        }
        await db.order_history.insert_one(history_entry)

        # Close position
        await db.positions.delete_one({"id": position["id"]})
        total_pnl += pnl
        closed_count += 1

    return {
        "success": True,
        "closed_count": closed_count,
        "total_pnl": round(total_pnl, 2)
    }


@router.get("/history")
async def get_order_history(
    limit: int = Query(50, ge=1, le=500),
    current_user: dict = Depends(get_current_active_user)
):
    """Get user's closed position history."""
    db = get_database()

    history = await db.order_history.find(
        {"user_id": current_user["id"]}, {"_id": 0}
    ).sort("closed_at", -1).limit(limit).to_list(limit)

    return history


@router.get("/summary")
async def get_positions_summary(current_user: dict = Depends(get_current_active_user)):
    """Get summary of all positions."""
    db = get_database()

    positions = await db.positions.find(
        {"user_id": current_user["id"]}, {"_id": 0}
    ).to_list(1000)

    total_pnl = 0.0
    total_margin = 0.0

    for position in positions:
        current_price = get_market_price(position["symbol"])

        if position["side"] == "BUY":
            pnl = (current_price - position["entry_price"]) * position["quantity"]
        else:
            pnl = (position["entry_price"] - current_price) * position["quantity"]

        total_pnl += pnl
        total_margin += calculate_margin(
            position["symbol"],
            position["quantity"],
            position["entry_price"],
            position["position_type"]
        )

    return {
        "total_positions": len(positions),
        "total_pnl": round(total_pnl, 2),
        "total_margin_used": round(total_margin, 2)
    }
