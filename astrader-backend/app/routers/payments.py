"""
Payment methods endpoints.
"""

from fastapi import APIRouter, Depends, HTTPException, status

from app.core.auth import get_admin_user, get_current_active_user
from app.core.supabase import supabase
from app.models.payment import (
    PaymentMethodCreate,
    PaymentMethodResponse,
    PaymentMethodUpdate,
)

router = APIRouter(prefix="/payment-methods", tags=["Payment Methods"])


@router.get("/active")
async def get_active_payment_methods(
    current_user: dict = Depends(get_current_active_user)
):
    """
    Get all active payment methods for users to make deposits.
    """
    response = supabase.table("payment_methods").select("*").eq(
        "is_active", True
    ).order("display_order").execute()

    return {"payment_methods": response.data}


@router.get("/all")
async def get_all_payment_methods(admin_user: dict = Depends(get_admin_user)):
    """
    Get all payment methods (admin only).
    """
    response = supabase.table("payment_methods").select("*").order(
        "display_order"
    ).execute()

    return {"payment_methods": response.data}


@router.post("/", response_model=PaymentMethodResponse, status_code=status.HTTP_201_CREATED)
async def create_payment_method(
    payment_method: PaymentMethodCreate,
    admin_user: dict = Depends(get_admin_user)
):
    """
    Create a new payment method (admin only).
    """
    data = payment_method.model_dump(exclude_unset=True)

    response = supabase.table("payment_methods").insert(data).execute()

    if not response.data:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to create payment method"
        )

    return response.data[0]


@router.get("/{payment_id}", response_model=PaymentMethodResponse)
async def get_payment_method(
    payment_id: str,
    admin_user: dict = Depends(get_admin_user)
):
    """
    Get a specific payment method (admin only).
    """
    response = supabase.table("payment_methods").select("*").eq(
        "id", payment_id
    ).single().execute()

    if not response.data:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Payment method not found"
        )

    return response.data


@router.put("/{payment_id}", response_model=PaymentMethodResponse)
async def update_payment_method(
    payment_id: str,
    updates: PaymentMethodUpdate,
    admin_user: dict = Depends(get_admin_user)
):
    """
    Update a payment method (admin only).
    """
    update_data = updates.model_dump(exclude_unset=True)

    if not update_data:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="No fields to update"
        )

    response = supabase.table("payment_methods").update(
        update_data
    ).eq("id", payment_id).execute()

    if not response.data:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Payment method not found"
        )

    return response.data[0]


@router.delete("/{payment_id}")
async def delete_payment_method(
    payment_id: str,
    admin_user: dict = Depends(get_admin_user)
):
    """
    Delete a payment method (admin only).
    """
    response = supabase.table("payment_methods").delete().eq(
        "id", payment_id
    ).execute()

    if not response.data:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Payment method not found"
        )

    return {"message": "Payment method deleted"}
