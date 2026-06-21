import asyncio
import logging
import uuid

from app.tasks.celery_app import celery_app
from app.config import get_settings

logger = logging.getLogger(__name__)
settings = get_settings()


@celery_app.task(name="app.tasks.email.send_receipt_email", bind=True, max_retries=3)
def send_receipt_email(self, order_id: str, user_email: str, user_name: str) -> dict:
    """
    Send an order receipt email via Resend API.
    Falls back to logging if RESEND_API_KEY is not configured.
    """
    from sqlalchemy.ext.asyncio import create_async_engine, async_sessionmaker, AsyncSession
    from sqlalchemy import select
    from app.models.order import Order

    try:
        order_uuid = uuid.UUID(order_id)

        async def fetch_order():
            engine = create_async_engine(settings.DATABASE_URL, echo=False)
            SessionLocal = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
            async with SessionLocal() as session:
                result = await session.execute(select(Order).where(Order.id == order_uuid))
                return result.scalar_one_or_none()

        loop = asyncio.new_event_loop()
        order = loop.run_until_complete(fetch_order())
        loop.close()

        if not order:
            logger.warning(f"[email] Order {order_id} not found for email")
            return {"status": "skipped"}

        html_body = _build_email_html(order, user_name)

        if settings.RESEND_API_KEY and settings.RESEND_API_KEY.startswith("re_"):
            _send_via_resend(user_email, order_id, html_body)
        else:
            # Mock: log the email content
            logger.info(
                f"[email][MOCK] Receipt email for order {order_id} → {user_email}\n"
                f"Subject: Order Confirmed #{str(order_id)[:8].upper()}\n"
                f"Total: ₹{float(order.total_amount):.2f}"
            )

        return {"status": "success", "recipient": user_email}

    except Exception as exc:
        logger.error(f"[email] Error sending email for order {order_id}: {exc}")
        raise self.retry(exc=exc, countdown=120)


def _send_via_resend(to_email: str, order_id: str, html_body: str) -> None:
    """Send email via Resend REST API."""
    import httpx

    response = httpx.post(
        "https://api.resend.com/emails",
        headers={
            "Authorization": f"Bearer {settings.RESEND_API_KEY}",
            "Content-Type": "application/json",
        },
        json={
            "from": settings.RESEND_FROM_EMAIL,
            "to": [to_email],
            "subject": f"Order Confirmed #{str(order_id)[:8].upper()} — Thank you!",
            "html": html_body,
        },
        timeout=15.0,
    )
    response.raise_for_status()
    logger.info(f"[email] Sent via Resend to {to_email}, id={response.json().get('id')}")


def _build_email_html(order, user_name: str) -> str:
    """Build a clean HTML email body."""
    items_html = "".join(
        f"""
        <tr>
          <td style="padding:8px;border-bottom:1px solid #eee;">{item.product_name}</td>
          <td style="padding:8px;border-bottom:1px solid #eee;text-align:center;">{item.quantity}</td>
          <td style="padding:8px;border-bottom:1px solid #eee;text-align:right;">₹{float(item.unit_price):.2f}</td>
          <td style="padding:8px;border-bottom:1px solid #eee;text-align:right;">₹{item.subtotal:.2f}</td>
        </tr>
        """
        for item in order.items
    )
    return f"""
    <html><body style="font-family:Inter,Arial,sans-serif;background:#f4f4f5;margin:0;padding:0;">
      <div style="max-width:600px;margin:40px auto;background:#fff;border-radius:12px;overflow:hidden;box-shadow:0 4px 24px rgba(0,0,0,0.08);">
        <div style="background:#1a1a2e;padding:32px;text-align:center;">
          <h1 style="color:#fff;margin:0;font-size:24px;">Order Confirmed! 🎉</h1>
        </div>
        <div style="padding:32px;">
          <p style="font-size:16px;color:#333;">Hi <strong>{user_name}</strong>,</p>
          <p style="color:#555;">Your order has been confirmed and payment received. Here's your summary:</p>
          <div style="background:#f8f9fa;border-radius:8px;padding:16px;margin:16px 0;">
            <p style="margin:4px 0;color:#555;"><strong>Order ID:</strong> {str(order.id)[:8].upper()}</p>
            <p style="margin:4px 0;color:#555;"><strong>Payment ID:</strong> {order.razorpay_payment_id or "N/A"}</p>
            <p style="margin:4px 0;color:#555;"><strong>Status:</strong> <span style="color:#22c55e;font-weight:bold;">PAID</span></p>
          </div>
          <table style="width:100%;border-collapse:collapse;margin-top:16px;">
            <thead>
              <tr style="background:#1a1a2e;color:#fff;">
                <th style="padding:10px;text-align:left;">Product</th>
                <th style="padding:10px;text-align:center;">Qty</th>
                <th style="padding:10px;text-align:right;">Unit Price</th>
                <th style="padding:10px;text-align:right;">Subtotal</th>
              </tr>
            </thead>
            <tbody>{items_html}</tbody>
            <tfoot>
              <tr>
                <td colspan="3" style="padding:12px;text-align:right;font-weight:bold;font-size:16px;">Total</td>
                <td style="padding:12px;text-align:right;font-weight:bold;font-size:16px;color:#1a1a2e;">₹{float(order.total_amount):.2f}</td>
              </tr>
            </tfoot>
          </table>
          <p style="color:#888;font-size:13px;margin-top:24px;">If you have questions, reply to this email. Thank you for shopping with us!</p>
        </div>
        <div style="background:#f4f4f5;padding:16px;text-align:center;">
          <p style="color:#aaa;font-size:12px;margin:0;">E-Commerce Platform · Powered by FastAPI</p>
        </div>
      </div>
    </body></html>
    """
