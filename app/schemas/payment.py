import uuid
from typing import Optional

from pydantic import BaseModel


class RazorpayOrderCreate(BaseModel):
    order_id: uuid.UUID  # internal order id


class RazorpayOrderResponse(BaseModel):
    razorpay_order_id: str
    razorpay_key_id: str
    amount: int  # in paise
    currency: str
    order_id: uuid.UUID


class PaymentVerify(BaseModel):
    razorpay_order_id: str
    razorpay_payment_id: str
    razorpay_signature: str


class PaymentVerifyResponse(BaseModel):
    success: bool
    order_id: Optional[uuid.UUID] = None
    message: str


class WebhookEvent(BaseModel):
    event: str
    payload: dict
