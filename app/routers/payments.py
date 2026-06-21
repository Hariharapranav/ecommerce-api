import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import get_settings
from app.database import get_db
from app.dependencies import get_current_active_user
from app.models.order import Order, OrderStatus
from app.models.user import User
from app.schemas.payment import PaymentVerify, PaymentVerifyResponse, RazorpayOrderResponse
from app.services.payment_service import create_razorpay_order, verify_payment_signature
from app.tasks.celery_app import celery_app
from app.tasks.email import send_receipt_email
from app.tasks.invoice import generate_invoice
from app.tasks.stock_sync import sync_stock

settings = get_settings()
router = APIRouter(prefix="/payments", tags=["Payments"])


@router.get("/order/{order_id}", response_model=RazorpayOrderResponse)
async def get_razorpay_order_details(
    order_id: uuid.UUID,
    current_user: Annotated[User, Depends(get_current_active_user)],
    db: AsyncSession = Depends(get_db),
):
    """
    Get Razorpay order details for client-side checkout initialization.
    Returns razorpay_order_id and key_id needed for Razorpay JS SDK.
    """
    result = await db.execute(
        select(Order).where(
            Order.id == order_id,
            Order.tenant_id == current_user.tenant_id,
            Order.user_id == current_user.id,
        )
    )
    order = result.scalar_one_or_none()
    if not order:
        raise HTTPException(status_code=404, detail="Order not found")
    if order.status != OrderStatus.pending:
        raise HTTPException(
            status_code=400, detail=f"Order is already '{order.status}', cannot initiate payment"
        )
    if not order.razorpay_order_id:
        raise HTTPException(status_code=400, detail="No Razorpay order associated")

    return RazorpayOrderResponse(
        razorpay_order_id=order.razorpay_order_id,
        razorpay_key_id=settings.RAZORPAY_KEY_ID,
        amount=int(float(order.total_amount) * 100),
        currency=order.currency,
        order_id=order.id,
    )


@router.post("/verify", response_model=PaymentVerifyResponse)
async def verify_payment(
    payload: PaymentVerify,
    current_user: Annotated[User, Depends(get_current_active_user)],
    db: AsyncSession = Depends(get_db),
):
    """
    Client-side payment verification endpoint.
    Called after Razorpay checkout completes on the frontend.
    Verifies signature and marks order as paid.
    """
    # Verify HMAC signature
    is_valid = verify_payment_signature(
        payload.razorpay_order_id,
        payload.razorpay_payment_id,
        payload.razorpay_signature,
    )
    if not is_valid:
        raise HTTPException(status_code=400, detail="Invalid payment signature")

    # Find the order
    result = await db.execute(
        select(Order).where(
            Order.razorpay_order_id == payload.razorpay_order_id,
            Order.tenant_id == current_user.tenant_id,
        )
    )
    order = result.scalar_one_or_none()
    if not order:
        raise HTTPException(status_code=404, detail="Order not found")

    if order.status == OrderStatus.paid:
        return PaymentVerifyResponse(success=True, order_id=order.id, message="Already paid")

    # Update order status
    order.status = OrderStatus.paid
    order.razorpay_payment_id = payload.razorpay_payment_id
    order.razorpay_signature = payload.razorpay_signature
    await db.commit()

    # Enqueue Celery tasks
    generate_invoice.delay(str(order.id))
    sync_stock.delay(str(order.id))
    if order.user_id:
        user_result = await db.execute(
            select(User).where(User.id == order.user_id)
        )
        user = user_result.scalar_one_or_none()
        if user:
            send_receipt_email.delay(str(order.id), user.email, user.full_name or "Customer")

    return PaymentVerifyResponse(
        success=True,
        order_id=order.id,
        message="Payment verified successfully. Order confirmed.",
    )
