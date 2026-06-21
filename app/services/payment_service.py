import hashlib
import hmac
import logging

import razorpay

from app.config import get_settings

settings = get_settings()
logger = logging.getLogger(__name__)


def get_razorpay_client() -> razorpay.Client:
    return razorpay.Client(
        auth=(settings.RAZORPAY_KEY_ID, settings.RAZORPAY_KEY_SECRET)
    )


def create_razorpay_order(amount_inr: float, currency: str = "INR", receipt: str = "") -> dict:
    """
    Create a Razorpay order.
    amount_inr: amount in INR (will be converted to paise)
    Returns Razorpay order dict with id, amount, currency, etc.
    """
    client = get_razorpay_client()
    amount_paise = int(round(amount_inr * 100))
    data = {
        "amount": amount_paise,
        "currency": currency,
        "receipt": receipt[:40],  # Razorpay receipt max 40 chars
        "payment_capture": 1,  # auto capture
    }
    logger.info(f"Creating Razorpay order: receipt={receipt}, amount={amount_paise}")
    order = client.order.create(data=data)
    logger.info(f"Razorpay order created: {order['id']}")
    return order


def verify_payment_signature(
    razorpay_order_id: str,
    razorpay_payment_id: str,
    razorpay_signature: str,
) -> bool:
    """
    Verify Razorpay payment signature using HMAC-SHA256.
    """
    message = f"{razorpay_order_id}|{razorpay_payment_id}"
    expected = hmac.new(
        key=settings.RAZORPAY_KEY_SECRET.encode("utf-8"),
        msg=message.encode("utf-8"),
        digestmod=hashlib.sha256,
    ).hexdigest()
    return hmac.compare_digest(expected, razorpay_signature)


def verify_webhook_signature(payload_body: bytes, signature: str) -> bool:
    """
    Verify Razorpay webhook signature.
    """
    expected = hmac.new(
        key=settings.RAZORPAY_WEBHOOK_SECRET.encode("utf-8"),
        msg=payload_body,
        digestmod=hashlib.sha256,
    ).hexdigest()
    return hmac.compare_digest(expected, signature)
