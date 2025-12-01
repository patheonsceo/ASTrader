"""
Position management endpoints using the Trading Engine.

Positions represent open trades with real-time P&L calculation.
"""

from datetime import datetime, timezone
from decimal import Decimal
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, Field

from app.core.auth import get_current_active_user
from app.core.mongodb import get_database
from app.core.trading_engine import get_trading_engine

router = APIRouter(prefix="/positions", tags=["Positions"])


# =============================================================================
# Request/Response Models
# =============================================================================

class ModifyPositionRequest(BaseModel):
    """Request to modify position SL/TP."""
    stop_loss: Optional[float] = Field(None, description="New stop-loss price")
    take_profit: Optional[float] = Field(None, description="New take-profit price")


class ClosePositionResponse(BaseModel):
    """Response after closing a position."""
    success: bool
    positionId: str
    pnl: float
    closingPrice: float
    closedAt: str


class CloseAllResponse(BaseModel):
    """Response after closing multiple positions."""
    success: bool
    closedCount: int
    totalPnl: float


class PositionSummary(BaseModel):
    """Summary of all user positions."""
    totalPositions: int
    totalPnl: float
    totalMarginUsed: float


# =============================================================================
# Endpoints
# =============================================================================

@router.get("/")
async def get_positions(
    current_user: dict = Depends(get_current_active_user)
):
    """
    Get all open positions with real-time P&L.
    
    P&L is calculated using current market prices from AngelOne.
    Positions include margin used, entry price, and current values.
    """
    trading_engine = get_trading_engine()
    positions = await trading_engine.get_user_positions(current_user["id"])
    
    return [p.to_dict() for p in positions]


@router.get("/summary", response_model=PositionSummary)
async def get_positions_summary(
    current_user: dict = Depends(get_current_active_user)
):
    """
    Get summary of all positions.
    
    Returns total P&L, margin used, and position count.
    """
    trading_engine = get_trading_engine()
    summary = await trading_engine.get_positions_summary(current_user["id"])
    
    return {
        "totalPositions": summary["totalPositions"],
        "totalPnl": summary["totalPnl"],
        "totalMarginUsed": summary["totalMarginUsed"]
    }


@router.get("/{position_id}")
async def get_position(
    position_id: str,
    current_user: dict = Depends(get_current_active_user)
):
    """Get details of a specific position."""
    trading_engine = get_trading_engine()
    position = await trading_engine._get_position(position_id, current_user["id"])
    
    if not position:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Position not found"
        )
    
    return position.to_dict()


@router.post("/{position_id}/close", response_model=ClosePositionResponse)
async def close_position(
    position_id: str,
    current_user: dict = Depends(get_current_active_user)
):
    """
    Close a specific position at current market price.
    
    P&L will be calculated and added/subtracted from wallet balance (points).
    Margin will be released.
    """
    trading_engine = get_trading_engine()
    
    try:
        result = await trading_engine.close_position(position_id, current_user["id"])
        return ClosePositionResponse(
            success=True,
            positionId=result["positionId"],
            pnl=result["pnl"],
            closingPrice=result["closingPrice"],
            closedAt=result["closedAt"]
        )
    except ValueError as e:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=str(e)
        )
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to close position: {str(e)}"
        )


@router.post("/close-all", response_model=CloseAllResponse)
async def close_all_positions(
    filter_type: Optional[str] = Query(
        None,
        alias="type",
        description="Filter: 'all', 'profit', or 'loss'"
    ),
    current_user: dict = Depends(get_current_active_user)
):
    """
    Close all positions (or filtered by profit/loss).
    
    **Filters:**
    - `all` or None: Close all positions
    - `profit`: Close only profitable positions
    - `loss`: Close only losing positions
    """
    trading_engine = get_trading_engine()
    
    result = await trading_engine.close_all_positions(
        current_user["id"],
        filter_type
    )
    
    return CloseAllResponse(
        success=True,
        closedCount=result["closedCount"],
        totalPnl=result["totalPnl"]
    )


@router.put("/{position_id}/modify")
async def modify_position(
    position_id: str,
    modifications: ModifyPositionRequest,
    current_user: dict = Depends(get_current_active_user)
):
    """
    Modify position stop-loss and/or take-profit levels.
    
    Changes take effect immediately for the next price update.
    """
    db = get_database()
    
    # Get position
    position_doc = await db.positions.find_one({
        "id": position_id,
        "user_id": current_user["id"]
    })
    
    if not position_doc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Position not found"
        )
    
    # Prepare updates
    updates = {"updated_at": datetime.now(timezone.utc).isoformat()}
    
    if modifications.stop_loss is not None:
        updates["stopLoss"] = modifications.stop_loss
        updates["stop_loss"] = modifications.stop_loss
    
    if modifications.take_profit is not None:
        updates["takeProfit"] = modifications.take_profit
        updates["take_profit"] = modifications.take_profit
    
    # Update in database
    await db.positions.update_one(
        {"id": position_id},
        {"$set": updates}
    )
    
    # Update in-memory position
    trading_engine = get_trading_engine()
    if current_user["id"] in trading_engine._positions:
        if position_id in trading_engine._positions[current_user["id"]]:
            pos = trading_engine._positions[current_user["id"]][position_id]
            if modifications.stop_loss is not None:
                pos.stop_loss = Decimal(str(modifications.stop_loss))
            if modifications.take_profit is not None:
                pos.take_profit = Decimal(str(modifications.take_profit))
    
    return {
        "success": True,
        "message": "Position modified",
        "positionId": position_id,
        "stopLoss": modifications.stop_loss,
        "takeProfit": modifications.take_profit
    }


@router.get("/history/closed")
async def get_closed_positions_history(
    limit: int = Query(50, ge=1, le=500, description="Maximum positions to return"),
    current_user: dict = Depends(get_current_active_user)
):
    """
    Get history of closed positions.
    
    Includes entry/exit prices, P&L, and timestamps.
    """
    db = get_database()
    
    history = await db.order_history.find(
        {"user_id": current_user["id"]},
        {"_id": 0}
    ).sort("closed_at", -1).limit(limit).to_list(limit)
    
    return history


@router.get("/pnl/daily")
async def get_daily_pnl(
    days: int = Query(30, ge=1, le=365, description="Number of days"),
    current_user: dict = Depends(get_current_active_user)
):
    """
    Get daily P&L summary for the past N days.
    
    Aggregates closed position P&L by date.
    """
    from datetime import timedelta
    
    db = get_database()
    
    # Calculate date range
    end_date = datetime.now(timezone.utc)
    start_date = end_date - timedelta(days=days)
    
    # Get closed positions in range
    history = await db.order_history.find({
        "user_id": current_user["id"],
        "closed_at": {"$gte": start_date.isoformat()}
    }, {"_id": 0}).to_list(10000)
    
    # Aggregate by date
    daily_pnl = {}
    for pos in history:
        closed_at = pos.get("closed_at", "")
        if closed_at:
            date = closed_at[:10]  # YYYY-MM-DD
            if date not in daily_pnl:
                daily_pnl[date] = {"date": date, "pnl": 0, "trades": 0}
            daily_pnl[date]["pnl"] += pos.get("pnl", 0)
            daily_pnl[date]["trades"] += 1
    
    # Sort by date
    result = sorted(daily_pnl.values(), key=lambda x: x["date"], reverse=True)
    
    return {
        "dailyPnl": result,
        "totalPnl": sum(d["pnl"] for d in result),
        "totalTrades": sum(d["trades"] for d in result)
    }
