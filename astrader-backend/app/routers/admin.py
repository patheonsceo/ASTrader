"""
Admin endpoints for managing users, deposits, and transactions.
"""

from fastapi import APIRouter, Depends, HTTPException, Query, status

from app.core.auth import get_admin_user
from app.core.supabase import supabase
from app.models.deposit import (
    DepositApproval,
    DepositListResponse,
    DepositRejection,
    DepositRequestResponse,
)
from app.models.transaction import BalanceAdjustment, TransactionListResponse
from app.models.user import UserListResponse, UserProfileResponse

router = APIRouter(prefix="/admin", tags=["Admin"])


# -----------------------------------------------------------------------------
# Deposit Management
# -----------------------------------------------------------------------------

@router.get("/deposits/pending", response_model=DepositListResponse)
async def get_pending_deposits(
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    admin_user: dict = Depends(get_admin_user)
):
    """
    Get all pending deposit requests.
    """
    offset = (page - 1) * page_size

    # Get deposits with user info
    response = supabase.table("deposit_requests").select(
        "*, user_profiles(email, full_name)", count="exact"
    ).eq("status", "pending").order(
        "created_at", desc=True
    ).range(offset, offset + page_size - 1).execute()

    # Flatten user info into deposit response
    deposits = []
    for deposit in response.data:
        user_info = deposit.pop("user_profiles", {}) or {}
        deposit["user_email"] = user_info.get("email")
        deposit["user_name"] = user_info.get("full_name")
        deposits.append(deposit)

    return DepositListResponse(
        deposits=deposits,
        total=response.count or 0,
        page=page,
        page_size=page_size
    )


@router.get("/deposits/history", response_model=DepositListResponse)
async def get_deposit_history(
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    status_filter: str = Query(None, alias="status"),
    admin_user: dict = Depends(get_admin_user)
):
    """
    Get deposit history with optional status filter.
    """
    offset = (page - 1) * page_size

    query = supabase.table("deposit_requests").select(
        "*, user_profiles(email, full_name)", count="exact"
    )

    if status_filter:
        query = query.eq("status", status_filter)

    response = query.order(
        "created_at", desc=True
    ).range(offset, offset + page_size - 1).execute()

    # Flatten user info
    deposits = []
    for deposit in response.data:
        user_info = deposit.pop("user_profiles", {}) or {}
        deposit["user_email"] = user_info.get("email")
        deposit["user_name"] = user_info.get("full_name")
        deposits.append(deposit)

    return DepositListResponse(
        deposits=deposits,
        total=response.count or 0,
        page=page,
        page_size=page_size
    )


@router.get("/deposits/{deposit_id}", response_model=DepositRequestResponse)
async def get_deposit_details(
    deposit_id: str,
    admin_user: dict = Depends(get_admin_user)
):
    """
    Get details of a specific deposit request.
    """
    response = supabase.table("deposit_requests").select(
        "*, user_profiles(email, full_name)"
    ).eq("id", deposit_id).single().execute()

    if not response.data:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Deposit request not found"
        )

    # Flatten user info
    user_info = response.data.pop("user_profiles", {}) or {}
    response.data["user_email"] = user_info.get("email")
    response.data["user_name"] = user_info.get("full_name")

    return response.data


@router.post("/deposits/{deposit_id}/approve")
async def approve_deposit(
    deposit_id: str,
    approval: DepositApproval,
    admin_user: dict = Depends(get_admin_user)
):
    """
    Approve a deposit request and credit the user's wallet.

    This calls the database function that handles the atomic transaction.
    """
    # Call the approve_deposit database function
    response = supabase.rpc("approve_deposit", {
        "p_deposit_id": deposit_id,
        "p_approved_amount": float(approval.approved_amount),
        "p_admin_id": admin_user["id"],
        "p_admin_notes": approval.admin_notes
    }).execute()

    result = response.data

    if not result.get("success"):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=result.get("error", "Failed to approve deposit")
        )

    return result


@router.post("/deposits/{deposit_id}/reject")
async def reject_deposit(
    deposit_id: str,
    rejection: DepositRejection,
    admin_user: dict = Depends(get_admin_user)
):
    """
    Reject a deposit request.
    """
    # Call the reject_deposit database function
    response = supabase.rpc("reject_deposit", {
        "p_deposit_id": deposit_id,
        "p_admin_id": admin_user["id"],
        "p_admin_notes": rejection.admin_notes
    }).execute()

    result = response.data

    if not result.get("success"):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=result.get("error", "Failed to reject deposit")
        )

    return result


# -----------------------------------------------------------------------------
# User Management
# -----------------------------------------------------------------------------

@router.get("/users", response_model=UserListResponse)
async def get_all_users(
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    search: str = Query(None, description="Search by email or name"),
    admin_user: dict = Depends(get_admin_user)
):
    """
    Get all users with pagination.
    """
    offset = (page - 1) * page_size

    query = supabase.table("user_profiles").select("*", count="exact")

    # Apply search filter
    if search:
        query = query.or_(
            f"email.ilike.%{search}%,full_name.ilike.%{search}%"
        )

    response = query.order(
        "created_at", desc=True
    ).range(offset, offset + page_size - 1).execute()

    return UserListResponse(
        users=response.data,
        total=response.count or 0,
        page=page,
        page_size=page_size
    )


@router.get("/users/{user_id}", response_model=UserProfileResponse)
async def get_user_details(
    user_id: str,
    admin_user: dict = Depends(get_admin_user)
):
    """
    Get details of a specific user.
    """
    response = supabase.table("user_profiles").select("*").eq(
        "id", user_id
    ).single().execute()

    if not response.data:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="User not found"
        )

    return response.data


@router.post("/users/{user_id}/adjust-balance")
async def adjust_user_balance(
    user_id: str,
    adjustment: BalanceAdjustment,
    admin_user: dict = Depends(get_admin_user)
):
    """
    Manually adjust a user's wallet balance.

    Positive amount for credit, negative for debit.
    """
    # Call the admin_adjust_balance database function
    response = supabase.rpc("admin_adjust_balance", {
        "p_user_id": user_id,
        "p_amount": float(adjustment.amount),
        "p_admin_id": admin_user["id"],
        "p_description": adjustment.description
    }).execute()

    result = response.data

    if not result.get("success"):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=result.get("error", "Failed to adjust balance")
        )

    return result


@router.put("/users/{user_id}/status")
async def update_user_status(
    user_id: str,
    status_value: str = Query(..., alias="status", regex="^(active|suspended|blocked)$"),
    admin_user: dict = Depends(get_admin_user)
):
    """
    Update a user's account status.
    """
    response = supabase.table("user_profiles").update({
        "status": status_value
    }).eq("id", user_id).execute()

    if not response.data:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="User not found"
        )

    return {"message": f"User status updated to {status_value}"}


# -----------------------------------------------------------------------------
# Dashboard Statistics
# -----------------------------------------------------------------------------

@router.get("/stats")
async def get_dashboard_stats(admin_user: dict = Depends(get_admin_user)):
    """
    Get dashboard statistics for admin.
    """
    # Total users
    users_response = supabase.table("user_profiles").select(
        "*", count="exact", head=True
    ).execute()

    # Pending deposits count and sum
    pending_response = supabase.table("deposit_requests").select(
        "amount_claimed", count="exact"
    ).eq("status", "pending").execute()

    pending_count = pending_response.count or 0
    pending_amount = sum(
        d.get("amount_claimed", 0) for d in pending_response.data
    )

    # Today's approved deposits
    from datetime import datetime, timezone
    today_start = datetime.now(timezone.utc).replace(
        hour=0, minute=0, second=0, microsecond=0
    ).isoformat()

    # All approved deposits
    all_approved = supabase.table("deposit_requests").select(
        "approved_amount", count="exact"
    ).eq("status", "approved").execute()

    approved_count = all_approved.count or 0
    total_deposited = sum(
        d.get("approved_amount", 0) for d in all_approved.data if d.get("approved_amount")
    )

    # All rejected deposits
    rejected_response = supabase.table("deposit_requests").select(
        "id", count="exact"
    ).eq("status", "rejected").execute()

    rejected_count = rejected_response.count or 0

    # Total wallet balance (sum of all users)
    balance_response = supabase.table("user_profiles").select(
        "wallet_balance"
    ).execute()

    total_balance = sum(
        u.get("wallet_balance", 0) for u in balance_response.data
    )

    return {
        "total_users": users_response.count or 0,
        "total_balance": total_balance,
        "pending_deposits": pending_count,
        "approved_deposits": approved_count,
        "rejected_deposits": rejected_count,
        "total_deposited": total_deposited
    }
