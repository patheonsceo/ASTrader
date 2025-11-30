"""
Market data endpoints.
"""

from typing import Optional

from fastapi import APIRouter, Query

from app.core.market import MARKET_DATA, get_market_price

router = APIRouter(prefix="/market", tags=["Market Data"])


@router.get("/instruments")
async def get_instruments(
    exchange: Optional[str] = Query(None, description="Filter by exchange (MCX, FOREX)")
):
    """Get available trading instruments."""
    instruments = []

    for symbol, data in MARKET_DATA.items():
        # Filter by exchange if provided
        if exchange and not symbol.startswith(exchange):
            continue

        instruments.append({
            "symbol": symbol,
            "name": data["name"],
            "price": get_market_price(symbol),
            "change": data["change"],
            "change_percent": round((data["change"] / data["price"]) * 100, 2)
        })

    return instruments


@router.get("/quote/{symbol}")
async def get_quote(symbol: str):
    """Get real-time quote for a symbol."""
    if symbol not in MARKET_DATA:
        return {"error": "Symbol not found"}

    data = MARKET_DATA[symbol]
    current_price = get_market_price(symbol)

    return {
        "symbol": symbol,
        "name": data["name"],
        "price": current_price,
        "change": data["change"],
        "change_percent": round((data["change"] / data["price"]) * 100, 2),
        "bid": round(current_price * 0.9999, 2),
        "ask": round(current_price * 1.0001, 2)
    }
