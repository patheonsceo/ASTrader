# ASTrade Backend API

A FastAPI-based trading simulation platform with real-time market data from AngelOne SmartAPI.

## ⚠️ Important: This is a SIMULATION Platform

**No real trading occurs.** All trades are executed using **points** that represent deposited INR:
- User deposits real money → Admin approves → Points credited to account
- All trading (orders, positions, P&L) happens with these points
- Real market prices from AngelOne, but no actual trades are placed

---

## Features

- 🔐 **Supabase Authentication** - Email/Phone OTP login
- 💰 **Deposit System** - Manual approval workflow for deposits
- 📊 **Real-time Market Data** - Live prices from AngelOne SmartAPI
- 📈 **Simulated Trading** - Full order/position management with points
- 🔌 **WebSocket Updates** - Real-time price ticks and P&L updates
- ⚙️ **Auto SL/TP** - Automatic stop-loss and take-profit execution
- 🕐 **Intraday Auto-Close** - Positions auto-closed before market close

---

## Architecture

```
┌─────────────────────────────────────────────────────────────┐
│                    ASTrade Platform                          │
├─────────────────────────────────────────────────────────────┤
│                                                              │
│   ┌─────────────────┐    ┌─────────────────────────────┐   │
│   │  AngelOne API   │───▶│  FastAPI Backend            │   │
│   │  - WebSocket    │    │  - Trading Engine           │   │
│   │  - REST API     │    │  - WebSocket Server         │   │
│   └─────────────────┘    │  - Position Management      │   │
│                          └─────────────┬───────────────┘   │
│                                        │                    │
│   ┌─────────────────┐    ┌─────────────▼───────────────┐   │
│   │    Supabase     │◀───│    Next.js Frontend         │   │
│   │  - Auth         │    │  - Lightweight Charts       │   │
│   │  - User Data    │    │  - Real-time Updates        │   │
│   └─────────────────┘    └─────────────────────────────┘   │
│                                                              │
│   ┌─────────────────┐                                       │
│   │    MongoDB      │  Trading data (orders, positions)     │
│   └─────────────────┘                                       │
│                                                              │
└─────────────────────────────────────────────────────────────┘
```

---

## Quick Start

### 1. Install Dependencies

```bash
pip install -r requirements.txt
```

### 2. Configure Environment

```bash
cp .env.example .env
# Edit .env with your configuration
```

### 3. Run Database Migrations

Apply the Supabase migration in `database/migrations/001_initial_schema.sql` via:
- Supabase Dashboard → SQL Editor, or
- `supabase db push`

### 4. Start the Server

**Development:**
```bash
uvicorn app.main:app --reload
```

**Production:**
```bash
uvicorn app.main:app --host 0.0.0.0 --port 8000
```

---

## API Documentation

Once running, visit:
- **Swagger UI**: http://localhost:8000/docs
- **ReDoc**: http://localhost:8000/redoc

---

## Environment Variables

### Required

| Variable | Description |
|----------|-------------|
| `SUPABASE_URL` | Your Supabase project URL |
| `SUPABASE_ANON_KEY` | Supabase anonymous key |
| `SUPABASE_SERVICE_ROLE_KEY` | Supabase service role key |
| `SUPABASE_JWT_SECRET` | JWT secret for token verification |
| `MONGO_URL` | MongoDB connection string |

### Optional (AngelOne)

| Variable | Description |
|----------|-------------|
| `ANGELONE_API_KEY` | SmartAPI key |
| `ANGELONE_CLIENT_ID` | Your client ID |
| `ANGELONE_PASSWORD` | Trading password |
| `ANGELONE_TOTP_SECRET` | TOTP secret for 2FA |

If AngelOne is not configured, simulated market data is used.

---

## API Endpoints

### Authentication

| Method | Endpoint | Description |
|--------|----------|-------------|
| POST | `/api/auth/signup` | Register new user |
| POST | `/api/auth/send-otp` | Send OTP for login |
| POST | `/api/auth/verify-otp` | Verify OTP, get tokens |
| GET | `/api/auth/me` | Get current user |

### Market Data

| Method | Endpoint | Description |
|--------|----------|-------------|
| GET | `/api/market/instruments` | List all instruments |
| GET | `/api/market/quote/{symbol}` | Get real-time quote |
| GET | `/api/market/candles/{symbol}` | Historical candle data |
| GET | `/api/market/status` | Market open/close status |

### Trading

| Method | Endpoint | Description |
|--------|----------|-------------|
| POST | `/api/orders` | Place new order |
| GET | `/api/orders` | Get user's orders |
| DELETE | `/api/orders/{id}` | Cancel pending order |
| GET | `/api/positions` | Get open positions |
| POST | `/api/positions/{id}/close` | Close position |
| POST | `/api/positions/close-all` | Close all positions |
| GET | `/api/positions/summary` | Position summary with P&L |

### User & Deposits

| Method | Endpoint | Description |
|--------|----------|-------------|
| GET | `/api/users/profile` | User profile |
| GET | `/api/users/wallet-balance` | Current balance (points) |
| POST | `/api/deposits/request` | Request deposit |
| GET | `/api/deposits/my-requests` | User's deposit history |

### WebSocket

| Endpoint | Description |
|----------|-------------|
| `/api/ws` | Real-time market data |
| `/api/ws/trading` | Trading updates (authenticated) |

---

## WebSocket Protocol

### Connect

```javascript
const ws = new WebSocket('ws://localhost:8000/api/ws?token=YOUR_JWT');
```

### Subscribe to Symbols

```json
{
  "type": "subscribe",
  "symbols": ["MCX:GOLD", "MCX:SILVER"]
}
```

### Receive Ticks

```json
{
  "type": "tick",
  "data": {
    "token": "234654",
    "exchange": "MCX",
    "ltp": 62500.00,
    "open": 62400.00,
    "high": 62600.00,
    "low": 62350.00,
    "close": 62450.00,
    "change": 50.00,
    "changePercent": 0.08,
    "volume": 15000,
    "timestamp": "2024-01-15T10:30:00Z"
  }
}
```

### Position Update

```json
{
  "type": "position_update",
  "data": {
    "id": "uuid",
    "symbol": "GOLD",
    "pnl": 1500.00,
    "pnlPercent": 2.4,
    "currentPrice": 62600.00
  }
}
```

---

## Trading Instruments

| Symbol | Name | Lot Size | Margin (Intraday) |
|--------|------|----------|-------------------|
| GOLD | Gold | 1 | 20% |
| GOLDM | Gold Mini | 1 | 20% |
| SILVER | Silver | 1 | 20% |
| SILVERM | Silver Mini | 1 | 20% |
| CRUDEOIL | Crude Oil | 1 | 20% |
| NATURALGAS | Natural Gas | 1 | 20% |
| COPPER | Copper | 1 | 20% |

---

## Trading Logic

### Order Types

- **MARKET**: Execute immediately at current price
- **LIMIT**: Execute when price reaches specified level
- **STOP**: Trigger when price hits stop level

### Position Types

- **INTRADAY**: 20% margin, auto-closes before market close
- **CARRY_FORWARD**: 50% margin, holds overnight

### P&L Calculation

```
For LONG positions:
P&L = (Current Price - Entry Price) × Quantity × Multiplier

For SHORT positions:
P&L = (Entry Price - Current Price) × Quantity × Multiplier
```

### Margin Requirements

```
Required Margin = Position Value × Margin Rate

Where:
- Position Value = Price × Quantity × Multiplier
- Margin Rate = 20% (Intraday) or 50% (Carry Forward)
```

---

## Project Structure

```
astrader-backend/
├── app/
│   ├── core/
│   │   ├── angelone.py          # AngelOne REST client
│   │   ├── angelone_websocket.py # AngelOne WebSocket
│   │   ├── auth.py              # JWT verification
│   │   ├── config.py            # Settings
│   │   ├── mongodb.py           # MongoDB client
│   │   ├── supabase.py          # Supabase client
│   │   ├── trading_engine.py    # Order/position management
│   │   └── websocket_server.py  # Internal WS server
│   ├── models/
│   │   ├── auth.py              # Auth schemas
│   │   ├── deposit.py           # Deposit schemas
│   │   ├── trading.py           # Trading schemas
│   │   └── user.py              # User schemas
│   ├── routers/
│   │   ├── admin.py             # Admin endpoints
│   │   ├── auth.py              # Auth endpoints
│   │   ├── deposits.py          # Deposit endpoints
│   │   ├── market.py            # Market data endpoints
│   │   ├── orders.py            # Order endpoints
│   │   ├── positions.py         # Position endpoints
│   │   ├── users.py             # User endpoints
│   │   ├── watchlist.py         # Watchlist endpoints
│   │   └── websocket.py         # WebSocket endpoints
│   └── main.py                  # Application entry
├── database/
│   └── migrations/              # SQL migrations
├── tests/                       # Test files
├── .env.example                 # Environment template
├── requirements.txt             # Dependencies
├── FRONTEND_SETUP.md           # Frontend guide
└── README.md                    # This file
```

---

## Testing

```bash
# Run all tests
pytest

# Run with coverage
pytest --cov=app tests/

# Run specific test
pytest tests/test_deposits.py
```

---

## Frontend Integration

See [FRONTEND_SETUP.md](./FRONTEND_SETUP.md) for complete Next.js setup with:
- TradingView Lightweight Charts
- WebSocket integration
- Order forms and position tables
- Real-time price displays

---

## Getting AngelOne API Access

1. Open a trading account at [Angel One](https://www.angelone.in/)
2. Apply for SmartAPI access at [smartapi.angelbroking.com](https://smartapi.angelbroking.com/)
3. Get your API Key, Client ID from the dashboard
4. Enable TOTP 2FA and save the secret
5. Add credentials to `.env`

---

## License

Private - All rights reserved

---

## Support

For issues or questions, contact the development team.
