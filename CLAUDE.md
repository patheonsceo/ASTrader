# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Project Overview

ASTrade is a stock market tracking and trading simulation platform with two main components:

- **Frontend (astrader-frontend)**: Next.js 15 app with React 19, Better Auth, Inngest workflows, and MongoDB
- **Backend (astrader-backend)**: FastAPI Python API with Supabase authentication, MongoDB for trading data, and deposit management

## Development Commands

### Frontend (astrader-frontend)

```bash
# Development server with Turbopack
npm run dev

# Run Inngest dev server (required for event-driven workflows)
npx inngest-cli@latest dev

# Build for production
npm run build

# Start production server
npm start

# Lint
npm run lint

# Test database connection
node scripts/test-db.mjs
```

### Backend (astrader-backend)

```bash
# Development server with auto-reload
uvicorn app.main:app --reload

# Production server
uvicorn app.main:app --host 0.0.0.0 --port 8000

# Install dependencies
pip install -r requirements.txt

# Run tests
pytest

# Run specific test file
pytest tests/test_<name>.py
```

## Architecture

### Frontend Architecture

**Next.js App Router Structure:**
- `app/(root)/*` - Main authenticated pages (stocks, watchlist, dashboard)
- `app/(auth)/*` - Authentication pages (sign-in, sign-up)
- `app/api/inngest/route.ts` - Inngest webhook endpoint

**Key Directories:**
- `lib/actions/` - Server actions for data fetching (auth, finnhub, user, watchlist)
- `lib/inngest/` - Event-driven workflows (alerts, digests, sentiment analysis)
- `lib/better-auth/` - Authentication configuration
- `lib/nodemailer/` - Email notification system
- `database/` - Mongoose models and connection
- `components/` - React components (forms, Header, TradingViewWidget, etc.)
- `types/` - TypeScript type definitions

**Key Technologies:**
- Better Auth for authentication (framework-agnostic auth library)
- Inngest for event-driven workflows (price alerts, AI summaries, notifications)
- MongoDB/Mongoose for database
- Finnhub API for real-time stock data
- Gemini API for AI-powered insights
- Nodemailer for transactional emails
- Shadcn UI components with Radix UI primitives
- TailwindCSS v4 with PostCSS

**Path Aliases:**
- Use `@/*` for imports from project root (e.g., `@/lib/utils`, `@/components/ui`)

### Backend Architecture

**FastAPI Application:**
- `app/main.py` - Application entry point with CORS configuration
- `app/routers/` - API route handlers (auth, admin, deposits, market, orders, positions, payments, users, watchlist)
- `app/core/` - Core functionality (config, auth, supabase, mongodb, market data)
- `app/models/` - Pydantic models for request/response validation
- `database/migrations/` - Database migration scripts

**Authentication Flow:**
- Supabase handles user authentication (email/phone OTP)
- JWT tokens validated on protected endpoints
- Admin role-based access control
- Legacy admin auth still present for backwards compatibility

**Trading System:**
- Simulated trading with MCX (commodities) and FOREX instruments
- Real-time position tracking with P&L calculation
- Margin requirements: Intraday (20%), Carry Forward (50%)
- Order types: MARKET, LIMIT, STOP

**Database Strategy:**
- Supabase/PostgreSQL for user auth and deposit management
- MongoDB for trading data (positions, orders, watchlist)

### Key Integration Points

**Frontend → Backend:**
- Server actions in `lib/actions/` make API calls to FastAPI backend
- Authentication tokens from Better Auth passed to backend endpoints
- Real-time updates via Supabase Realtime (planned)

**Inngest Workflows:**
- Price alert monitoring and email notifications
- Daily market digest generation
- Earnings report summaries
- Sentiment analysis on news
- Event-driven, reliable background job processing

**External APIs:**
- Finnhub for stock market data (quotes, company info, news, filings)
- Gemini for AI-powered summaries and insights

## Environment Configuration

### Frontend (.env)

Required variables:
```
NODE_ENV=development
NEXT_PUBLIC_BASE_URL=http://localhost:3000
NEXT_PUBLIC_FINNHUB_API_KEY=<your_key>
FINNHUB_BASE_URL=https://finnhub.io/api/v1
MONGODB_URI=<mongodb_connection_string>
BETTER_AUTH_SECRET=<secret>
BETTER_AUTH_URL=http://localhost:3000
GEMINI_API_KEY=<your_key>
NODEMAILER_EMAIL=<email>
NODEMAILER_PASSWORD=<password>
```

### Backend (.env)

Required variables:
```
SUPABASE_URL=<supabase_project_url>
SUPABASE_ANON_KEY=<anon_key>
SUPABASE_SERVICE_ROLE_KEY=<service_role_key>
SUPABASE_JWT_SECRET=<jwt_secret>
MONGO_URL=mongodb://localhost:27017
DB_NAME=astrade
CORS_ORIGINS=http://localhost:3000
ADMIN_USERNAME=owner
ADMIN_PASSWORD=owner123
JWT_SECRET_KEY=<secret>
```

## Important Implementation Notes

### TypeScript Configuration
- Build errors and ESLint warnings are ignored in next.config.ts (`ignoreBuildErrors: true`, `ignoreDuringBuilds: true`)
- This is temporary - avoid introducing new type errors

### Better Auth Integration
- Framework-agnostic authentication library
- Supports email/password, social sign-on (Google, GitHub, Apple), and MFA
- Configuration in `lib/better-auth/auth.ts`

### Inngest Event-Driven Workflows
- All Inngest functions defined in `lib/inngest/functions.ts`
- Events trigger automated processes (alerts, summaries, notifications)
- Always run `npx inngest-cli@latest dev` alongside Next.js dev server
- Webhook endpoint at `/api/inngest/route.ts`

### API Endpoints Reference
- Comprehensive API documentation in `astrader-backend/API_DOCS.md`
- Auth endpoints: signup, send-otp, verify-otp, resend-otp
- User endpoints: profile, wallet-balance, transactions
- Deposit endpoints: request, my-requests, status tracking
- Admin endpoints: stats, deposits (pending/history), approve/reject, user management
- Trading endpoints: instruments, watchlist, orders, positions

### Testing
- Backend: pytest configuration in `pytest.ini`
- Test files follow pattern `test_*.py` in `tests/` directory
- Frontend: test database connection with `node scripts/test-db.mjs`

### Code Style
- Frontend follows Next.js 15 App Router conventions
- Backend follows FastAPI best practices with Pydantic validation
- Use async/await patterns consistently
- Server actions must have 'use server' directive
