# Database Migrations

This folder contains SQL migrations for the Supabase PostgreSQL database.

## Running Migrations

### Option 1: Supabase Dashboard (Recommended for initial setup)

1. Go to your Supabase project dashboard
2. Navigate to **SQL Editor**
3. Click **New query**
4. Copy and paste the contents of the migration file
5. Click **Run**

### Option 2: Supabase CLI

```bash
# Install Supabase CLI
npm install -g supabase

# Login to Supabase
supabase login

# Link to your project
supabase link --project-ref your-project-id

# Run migrations
supabase db push
```

## Migration Files

| File | Description |
|------|-------------|
| `001_initial_schema.sql` | Initial schema with all tables, RLS policies, triggers, and functions |

## Schema Overview

### Tables

- **user_profiles** - User data linked to auth.users
- **deposit_requests** - Deposit requests with approval workflow
- **wallet_transactions** - Audit log of all balance changes
- **payment_methods** - Admin-configured payment options

### Key Functions

- `approve_deposit(deposit_id, amount, admin_id, notes)` - Atomically approve deposit
- `reject_deposit(deposit_id, admin_id, notes)` - Reject deposit request
- `admin_adjust_balance(user_id, amount, admin_id, description)` - Manual balance adjustment
- `is_admin(user_id)` - Check if user has admin role

### RLS Policies Summary

| Table | Users Can | Admins Can |
|-------|-----------|------------|
| user_profiles | Read/update own (not balance/role) | Read/update all |
| deposit_requests | Create/read own | Read/update all |
| wallet_transactions | Read own | Read all |
| payment_methods | Read active | Full CRUD |

## Creating an Admin User

After a user signs up, promote them to admin:

```sql
UPDATE public.user_profiles
SET role = 'admin'
WHERE email = 'admin@example.com';
```

## Testing the Schema

```sql
-- Check tables exist
SELECT table_name FROM information_schema.tables
WHERE table_schema = 'public';

-- Check RLS is enabled
SELECT tablename, rowsecurity
FROM pg_tables
WHERE schemaname = 'public';

-- Test admin check function
SELECT public.is_admin('user-uuid-here');
```
