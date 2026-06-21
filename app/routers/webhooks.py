import logging

from fastapi import APIRouter, Depends, Header, HTTPException, Request, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.models.order import Order, OrderStatus
from app.models.user import User
from app.services.payment_service import verify_webhook_signature
from app.tasks.email import send_receipt_email
from app.tasks.invoice import generate_invoice
from app.tasks.stock_sync import sync_stock

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/webhooks", tags=["Webhooks"])


@router.post("/razorpay", status_code=status.HTTP_200_OK)
async def razorpay_webhook(
    request: Request,
    db: AsyncSession = Depends(get_db),
    x_razorpay_signature: str = Header(None),
):
    """
    Razorpay webhook endpoint.
    Handles payment.captured and payment.failed events.
    Verifies HMAC-SHA256 signature before processing.
    """
    raw_body = await request.body()

    # Verify webhook signature
    if not x_razorpay_signature:
        raise HTTPException(status_code=400, detail="Missing X-Razorpay-Signature header")

    if not verify_webhook_signature(raw_body, x_razorpay_signature):
        logger.warning("Invalid Razorpay webhook signature received")
        raise HTTPException(status_code=400, detail="Invalid webhook signature")

    payload = await request.json()
    event = payload.get("event", "")
    logger.info(f"Razorpay webhook received: event={event}")

    if event == "payment.captured":
        await _handle_payment_captured(db, payload)
    elif event == "payment.failed":
        await _handle_payment_failed(db, payload)
    elif event == "order.paid":
        logger.info("order.paid event received (handled via payment.captured)")
    else:
        logger.info(f"Unhandled webhook event: {event}")

    return {"status": "ok"}


async def _handle_payment_captured(db: AsyncSession, payload: dict) -> None:
    """Mark order as paid and trigger post-payment workflow."""
    try:
        payment = payload["payload"]["payment"]["entity"]
        razorpay_order_id = payment.get("order_id")
        razorpay_payment_id = payment.get("id")

        if not razorpay_order_id:
            logger.error("No order_id in payment.captured event")
            return

        result = await db.execute(
            select(Order).where(Order.razorpay_order_id == razorpay_order_id)
        )
        order = result.scalar_one_or_none()

        if not order:
            logger.warning(f"Order not found for razorpay_order_id={razorpay_order_id}")
            return

        if order.status == OrderStatus.paid:
            logger.info(f"Order {order.id} already paid, skipping")
            return

        # Update order
        order.status = OrderStatus.paid
        order.razorpay_payment_id = razorpay_payment_id
        await db.commit()
        logger.info(f"Order {order.id} marked as PAID via webhook")

        # Enqueue async tasks
        generate_invoice.delay(str(order.id))
        sync_stock.delay(str(order.id))

        # Fetch user email for receipt
        if order.user_id:
            user_result = await db.execute(
                select(User).where(User.id == order.user_id)
            )
            user = user_result.scalar_one_or_none()
            if user:
                send_receipt_email.delay(str(order.id), user.email, user.full_name or "Customer")

    except (KeyError, TypeError) as e:
        logger.error(f"Error parsing payment.captured webhook payload: {e}")


async def _handle_payment_failed(db: AsyncSession, payload: dict) -> None:
    """Log payment failure. Order remains pending for retry."""
    try:
        payment = payload["payload"]["payment"]["entity"]
        razorpay_order_id = payment.get("order_id")
        logger.warning(f"Payment FAILED for razorpay_order_id={razorpay_order_id}")
        # Order stays 'pending' — customer can retry payment
    except (KeyError, TypeError) as e:
        logger.error(f"Error parsing payment.failed webhook payload: {e}")
