"""
User profile and wallet endpoints.
"""

from fastapi import APIRouter, Depends, HTTPException, Query, status

from app.core.auth import get_current_active_user
from app.core.supabase import supabase
from app.models.user import UserProfileResponse, UserProfileUpdate
from app.models.transaction import TransactionListResponse

router = APIRouter(prefix="/users", tags=["Users"])


@router.get("/profile", response_model=UserProfileResponse)
async def get_profile(current_user: dict = Depends(get_current_active_user)):
    """
    Get the current user's profile.
    """
    return current_user


@router.put("/profile", response_model=UserProfileResponse)
async def update_profile(
    updates: UserProfileUpdate,
    current_user: dict = Depends(get_current_active_user)
):
    """
    Update the current user's profile.

    Note: Users cannot update their own wallet_balance or role.
    """
    update_data = updates.model_dump(exclude_unset=True)

    if not update_data:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="No fields to update"
        )

    response = supabase.table("user_profiles").update(
        update_data
    ).eq("id", current_user["id"]).execute()

    if not response.data:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Profile not found"
        )

    return response.data[0]


@router.get("/wallet-balance")
async def get_wallet_balance(current_user: dict = Depends(get_current_active_user)):
    """
    Get the current user's wallet balance.
    """
    return {
        "wallet_balance": current_user["wallet_balance"],
        "user_id": current_user["id"]
    }


@router.get("/transactions", response_model=TransactionListResponse)
async def get_transactions(
    page: int = Query(1, ge=1, description="Page number"),
    page_size: int = Query(20, ge=1, le=100, description="Items per page"),
    transaction_type: str = Query(None, description="Filter by transaction type"),
    current_user: dict = Depends(get_current_active_user)
):
    """
    Get the current user's transaction history.
    """
    # Calculate offset
    offset = (page - 1) * page_size

    # Build query
    query = supabase.table("wallet_transactions").select(
        "*", count="exact"
    ).eq("user_id", current_user["id"])

    # Apply filter if provided
    if transaction_type:
        query = query.eq("transaction_type", transaction_type)

    # Order and paginate
    response = query.order(
        "created_at", desc=True
    ).range(offset, offset + page_size - 1).execute()

    return TransactionListResponse(
        transactions=response.data,
        total=response.count or 0,
        page=page,
        page_size=page_size
    )
