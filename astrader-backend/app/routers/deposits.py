"""
Deposit request endpoints for users.
"""

from fastapi import APIRouter, Depends, HTTPException, Query, status

from app.core.auth import get_current_active_user
from app.core.supabase import supabase
from app.models.deposit import (
    DepositListResponse,
    DepositRequestCreate,
    DepositRequestResponse,
)

router = APIRouter(prefix="/deposits", tags=["Deposits"])


@router.post("/request", response_model=DepositRequestResponse, status_code=status.HTTP_201_CREATED)
async def create_deposit_request(
    deposit: DepositRequestCreate,
    current_user: dict = Depends(get_current_active_user)
):
    """
    Create a new deposit request.

    The user claims to have made a payment and provides the UTR/reference.
    Admin will verify and approve/reject the request.
    """
    # Insert deposit request
    response = supabase.table("deposit_requests").insert({
        "user_id": current_user["id"],
        "amount_claimed": float(deposit.amount_claimed),
        "payment_method": deposit.payment_method,
        "payment_reference": deposit.payment_reference,
        "payment_proof_url": deposit.payment_proof_url,
        "status": "pending"
    }).execute()

    if not response.data:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to create deposit request"
        )

    return response.data[0]


@router.get("/my-requests", response_model=DepositListResponse)
async def get_my_deposit_requests(
    page: int = Query(1, ge=1, description="Page number"),
    page_size: int = Query(20, ge=1, le=100, description="Items per page"),
    status_filter: str = Query(None, alias="status", description="Filter by status"),
    current_user: dict = Depends(get_current_active_user)
):
    """
    Get the current user's deposit requests.
    """
    offset = (page - 1) * page_size

    # Build query
    query = supabase.table("deposit_requests").select(
        "*", count="exact"
    ).eq("user_id", current_user["id"])

    # Apply status filter
    if status_filter:
        query = query.eq("status", status_filter)

    # Order and paginate
    response = query.order(
        "created_at", desc=True
    ).range(offset, offset + page_size - 1).execute()

    return DepositListResponse(
        deposits=response.data,
        total=response.count or 0,
        page=page,
        page_size=page_size
    )


@router.get("/{deposit_id}", response_model=DepositRequestResponse)
async def get_deposit_request(
    deposit_id: str,
    current_user: dict = Depends(get_current_active_user)
):
    """
    Get details of a specific deposit request.

    Users can only view their own deposit requests.
    """
    response = supabase.table("deposit_requests").select("*").eq(
        "id", deposit_id
    ).eq("user_id", current_user["id"]).single().execute()

    if not response.data:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Deposit request not found"
        )

    return response.data
