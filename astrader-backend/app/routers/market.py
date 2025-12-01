"""
Market data endpoints.

Provides real-time and historical market data from AngelOne SmartAPI.
Falls back to simulated data if AngelOne is not configured.
"""

from datetime import datetime, timedelta, timezone
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status

from app.core.auth import get_optional_user
from app.core.config import settings
from app.core.websocket_server import get_market_data_manager
from app.core.trading_engine import INSTRUMENTS, get_instrument

router = APIRouter(prefix="/market", tags=["Market Data"])


# =============================================================================
# Simulated Market Data (Fallback)
# =============================================================================

# Base prices for simulation when AngelOne is not available
SIMULATED_PRICES = {
    "MCX:GOLD": {"name": "Gold", "price": 62500.0, "change": 150.0},
    "MCX:GOLDM": {"name": "Gold Mini", "price": 62500.0, "change": 150.0},
    "MCX:SILVER": {"name": "Silver", "price": 74200.0, "change": -120.0},
    "MCX:SILVERM": {"name": "Silver Mini", "price": 74200.0, "change": -120.0},
    "MCX:CRUDEOIL": {"name": "Crude Oil", "price": 6450.0, "change": 85.0},
    "MCX:NATURALGAS": {"name": "Natural Gas", "price": 245.0, "change": -5.0},
    "MCX:COPPER": {"name": "Copper", "price": 785.0, "change": 12.0},
}


def get_simulated_price(symbol: str) -> dict:
    """Get simulated price for a symbol."""
    import random
    
    base_data = SIMULATED_PRICES.get(symbol.upper())
    if not base_data:
        return None
    
    # Add small random fluctuation (±0.3%)
    fluctuation = random.uniform(-0.3, 0.3) / 100
    current_price = base_data["price"] * (1 + fluctuation)
    
    return {
        "symbol": symbol,
        "name": base_data["name"],
        "ltp": round(current_price, 2),
        "open": base_data["price"],
        "high": round(base_data["price"] * 1.005, 2),
        "low": round(base_data["price"] * 0.995, 2),
        "close": base_data["price"],
        "change": base_data["change"],
        "changePercent": round((base_data["change"] / base_data["price"]) * 100, 2),
        "volume": random.randint(10000, 100000),
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "source": "simulated"
    }


# =============================================================================
# Endpoints
# =============================================================================

@router.get("/instruments")
async def get_instruments(
    exchange: Optional[str] = Query(None, description="Filter by exchange (MCX)")
):
    """
    Get all available trading instruments.
    
    Returns instrument specifications including:
    - Symbol and name
    - Current price (live or simulated)
    - Lot size and multiplier
    - Margin requirements
    """
    market_data_manager = get_market_data_manager()
    instruments = []
    
    for symbol, spec in INSTRUMENTS.items():
        # Filter by exchange if provided
        if exchange and spec.exchange.upper() != exchange.upper():
            continue
        
        # Try to get live price
        tick = market_data_manager.get_latest_tick(symbol)
        
        if tick:
            # Live data available
            price_data = {
                "ltp": tick.ltp,
                "open": tick.open,
                "high": tick.high,
                "low": tick.low,
                "close": tick.close,
                "change": round(tick.ltp - tick.close, 2) if tick.close else 0,
                "changePercent": round(((tick.ltp - tick.close) / tick.close) * 100, 2) if tick.close else 0,
                "volume": tick.volume,
                "source": "live"
            }
        else:
            # Use simulated data
            sim = get_simulated_price(symbol)
            if sim:
                price_data = {
                    "ltp": sim["ltp"],
                    "open": sim["open"],
                    "high": sim["high"],
                    "low": sim["low"],
                    "close": sim["close"],
                    "change": sim["change"],
                    "changePercent": sim["changePercent"],
                    "volume": sim["volume"],
                    "source": "simulated"
                }
            else:
                continue
        
        instruments.append({
            "symbol": spec.symbol,
            "exchange": spec.exchange,
            "fullSymbol": f"{spec.exchange}:{spec.symbol}",
            "name": spec.name,
            "token": spec.token,
            "lotSize": spec.lot_size,
            "tickSize": float(spec.tick_size),
            "multiplier": spec.multiplier,
            "marginIntraday": float(spec.margin_intraday),
            "marginCarryforward": float(spec.margin_carryforward),
            **price_data
        })
    
    return instruments


@router.get("/quote/{symbol}")
async def get_quote(symbol: str):
    """
    Get real-time quote for a specific symbol.
    
    Returns current price, OHLC, volume, and bid/ask prices.
    """
    # Normalize symbol
    if ":" not in symbol:
        symbol = f"MCX:{symbol}"
    symbol = symbol.upper()
    
    # Validate instrument
    instrument = get_instrument(symbol)
    if not instrument:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Unknown instrument: {symbol}"
        )
    
    # Try live data first
    market_data_manager = get_market_data_manager()
    tick = market_data_manager.get_latest_tick(symbol)
    
    if tick:
        return {
            "symbol": instrument.symbol,
            "exchange": instrument.exchange,
            "fullSymbol": symbol,
            "name": instrument.name,
            "ltp": tick.ltp,
            "open": tick.open,
            "high": tick.high,
            "low": tick.low,
            "close": tick.close,
            "change": round(tick.ltp - tick.close, 2) if tick.close else 0,
            "changePercent": round(((tick.ltp - tick.close) / tick.close) * 100, 2) if tick.close else 0,
            "volume": tick.volume,
            "totalBuyQty": tick.total_buy_qty,
            "totalSellQty": tick.total_sell_qty,
            "avgPrice": tick.avg_price,
            "oi": tick.oi,
            "bid": round(tick.ltp * 0.9999, 2),
            "ask": round(tick.ltp * 1.0001, 2),
            "lastTradedTime": tick.last_traded_time.isoformat() if tick.last_traded_time else None,
            "timestamp": tick.timestamp.isoformat(),
            "source": "live"
        }
    
    # Fallback to simulated
    sim = get_simulated_price(symbol)
    if not sim:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Market data not available"
        )
    
    return {
        "symbol": instrument.symbol,
        "exchange": instrument.exchange,
        "fullSymbol": symbol,
        "name": instrument.name,
        "ltp": sim["ltp"],
        "open": sim["open"],
        "high": sim["high"],
        "low": sim["low"],
        "close": sim["close"],
        "change": sim["change"],
        "changePercent": sim["changePercent"],
        "volume": sim["volume"],
        "totalBuyQty": 0,
        "totalSellQty": 0,
        "avgPrice": sim["ltp"],
        "oi": 0,
        "bid": round(sim["ltp"] * 0.9999, 2),
        "ask": round(sim["ltp"] * 1.0001, 2),
        "lastTradedTime": None,
        "timestamp": sim["timestamp"],
        "source": "simulated"
    }


@router.get("/quotes")
async def get_multiple_quotes(
    symbols: str = Query(..., description="Comma-separated list of symbols")
):
    """
    Get quotes for multiple symbols at once.
    
    Example: `/market/quotes?symbols=GOLD,SILVER,CRUDEOIL`
    """
    symbol_list = [s.strip() for s in symbols.split(",")]
    quotes = []
    
    for symbol in symbol_list:
        try:
            quote = await get_quote(symbol)
            quotes.append(quote)
        except HTTPException:
            # Skip unavailable symbols
            continue
    
    return {"quotes": quotes}


@router.get("/candles/{symbol}")
async def get_candle_data(
    symbol: str,
    interval: str = Query("ONE_DAY", description="Candle interval: ONE_MINUTE, FIVE_MINUTE, FIFTEEN_MINUTE, THIRTY_MINUTE, ONE_HOUR, ONE_DAY"),
    from_date: Optional[str] = Query(None, description="Start date (YYYY-MM-DD)"),
    to_date: Optional[str] = Query(None, description="End date (YYYY-MM-DD)")
):
    """
    Get historical candle data for charting.
    
    **Intervals:**
    - ONE_MINUTE, FIVE_MINUTE, FIFTEEN_MINUTE
    - THIRTY_MINUTE, ONE_HOUR, ONE_DAY
    
    **Note:** Historical data requires AngelOne to be configured.
    Returns simulated data if not available.
    """
    # Normalize symbol
    if ":" not in symbol:
        symbol = f"MCX:{symbol}"
    symbol = symbol.upper()
    
    # Validate instrument
    instrument = get_instrument(symbol)
    if not instrument:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Unknown instrument: {symbol}"
        )
    
    # Set default date range (last 30 days)
    if not to_date:
        to_date = datetime.now().strftime("%Y-%m-%d")
    if not from_date:
        from_date = (datetime.now() - timedelta(days=30)).strftime("%Y-%m-%d")
    
    # Try to get from AngelOne
    if settings.is_angelone_configured:
        try:
            from app.core.angelone import get_angelone_client
            
            client = get_angelone_client()
            candles = await client.get_candle_data(
                exchange=instrument.exchange,
                symbol_token=instrument.token,
                interval=interval,
                from_date=f"{from_date} 09:00",
                to_date=f"{to_date} 23:30"
            )
            
            # Format for frontend
            formatted_candles = []
            for candle in candles:
                formatted_candles.append({
                    "time": candle[0],  # timestamp
                    "open": candle[1],
                    "high": candle[2],
                    "low": candle[3],
                    "close": candle[4],
                    "volume": candle[5]
                })
            
            return {
                "symbol": symbol,
                "interval": interval,
                "fromDate": from_date,
                "toDate": to_date,
                "candles": formatted_candles,
                "source": "live"
            }
            
        except Exception as e:
            # Fall through to simulated data
            pass
    
    # Generate simulated candle data
    sim_price = get_simulated_price(symbol)
    if not sim_price:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Historical data not available"
        )
    
    # Generate fake candles
    import random

    base_price = sim_price["close"]
    candles = []

    # Parse dates - handle ISO 8601 format by extracting just the date part
    from_date_str = from_date.split('T')[0] if 'T' in from_date else from_date
    to_date_str = to_date.split('T')[0] if 'T' in to_date else to_date

    current_date = datetime.strptime(from_date_str, "%Y-%m-%d")
    end_date = datetime.strptime(to_date_str, "%Y-%m-%d")
    
    while current_date <= end_date:
        # Skip weekends
        if current_date.weekday() < 5:
            variation = random.uniform(-0.02, 0.02)
            open_price = base_price * (1 + variation)
            high_price = open_price * (1 + random.uniform(0, 0.01))
            low_price = open_price * (1 - random.uniform(0, 0.01))
            close_price = open_price * (1 + random.uniform(-0.005, 0.005))
            
            candles.append({
                "time": current_date.strftime("%Y-%m-%d"),
                "open": round(open_price, 2),
                "high": round(high_price, 2),
                "low": round(low_price, 2),
                "close": round(close_price, 2),
                "volume": random.randint(50000, 200000)
            })
            
            base_price = close_price
        
        current_date += timedelta(days=1)
    
    return {
        "symbol": symbol,
        "interval": interval,
        "fromDate": from_date,
        "toDate": to_date,
        "candles": candles,
        "source": "simulated"
    }


@router.get("/status")
async def get_market_status():
    """
    Get current market status.
    
    Returns whether market is open, data source, and connection status.
    """
    from datetime import time as dt_time
    
    market_data_manager = get_market_data_manager()
    
    # Check MCX market hours (9:00 AM - 11:30 PM IST)
    ist = timezone(timedelta(hours=5, minutes=30))
    now = datetime.now(ist)
    current_time = now.time()
    
    market_open = dt_time(9, 0) <= current_time <= dt_time(23, 30)
    is_weekday = now.weekday() < 5
    is_trading = market_open and is_weekday
    
    # Check data source
    has_live_data = len(market_data_manager._latest_prices) > 0
    
    return {
        "isMarketOpen": is_trading,
        "currentTime": now.isoformat(),
        "marketHours": {
            "open": "09:00 IST",
            "close": "23:30 IST"
        },
        "dataSource": "live" if has_live_data else "simulated",
        "angeloneConfigured": settings.is_angelone_configured,
        "cachedInstruments": len(market_data_manager._latest_prices),
        "tradingDay": is_weekday
    }
