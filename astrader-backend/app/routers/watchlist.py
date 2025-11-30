"""
Watchlist endpoints.
"""

from fastapi import APIRouter, Depends, HTTPException, status

from app.core.auth import get_current_active_user
from app.core.market import MARKET_DATA, get_market_price
from app.core.mongodb import get_database
from app.models.trading import WatchlistItem, WatchlistAddRequest

router = APIRouter(prefix="/watchlist", tags=["Watchlist"])


@router.get("/")
async def get_watchlist(current_user: dict = Depends(get_current_active_user)):
    """Get user's watchlist with updated prices."""
    db = get_database()
    items = await db.watchlist.find(
        {"user_id": current_user["id"]}, {"_id": 0}
    ).to_list(1000)

    # Update prices for each item
    for item in items:
        current_price = get_market_price(item["symbol"])
        item["last_price"] = current_price
        if item["symbol"] in MARKET_DATA:
            item["change"] = MARKET_DATA[item["symbol"]]["change"]
            base_price = MARKET_DATA[item["symbol"]]["price"]
            item["change_percent"] = round((item["change"] / base_price) * 100, 2)

    return items


@router.post("/")
async def add_to_watchlist(
    request: WatchlistAddRequest,
    current_user: dict = Depends(get_current_active_user)
):
    """Add symbol to watchlist."""
    db = get_database()
    full_symbol = f"{request.exchange}:{request.symbol}"

    if full_symbol not in MARKET_DATA:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Symbol not found"
        )

    # Check if already exists
    existing = await db.watchlist.find_one({
        "user_id": current_user["id"],
        "symbol": full_symbol
    })

    if existing:
        return {"success": True, "message": "Already in watchlist"}

    # Create watchlist item
    item = WatchlistItem(
        user_id=current_user["id"],
        symbol=full_symbol,
        exchange=request.exchange,
        name=MARKET_DATA[full_symbol]["name"]
    )

    await db.watchlist.insert_one(item.model_dump())
    return {"success": True, "message": "Added to watchlist"}


@router.delete("/{symbol}")
async def remove_from_watchlist(
    symbol: str,
    current_user: dict = Depends(get_current_active_user)
):
    """Remove symbol from watchlist."""
    db = get_database()
    result = await db.watchlist.delete_one({
        "user_id": current_user["id"],
        "symbol": symbol
    })

    if result.deleted_count == 0:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Item not found in watchlist"
        )

    return {"success": True, "message": "Removed from watchlist"}
