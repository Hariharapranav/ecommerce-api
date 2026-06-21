import hashlib
import hmac
import json
import uuid
from unittest.mock import patch

import pytest
from httpx import AsyncClient

from app.config import get_settings

settings = get_settings()


@pytest.mark.asyncio
class TestWebhooks:
    def _make_signature(self, body: bytes) -> str:
        return hmac.new(
            key=settings.RAZORPAY_WEBHOOK_SECRET.encode(),
            msg=body,
            digestmod=hashlib.sha256,
        ).hexdigest()

    async def test_webhook_missing_signature(self, client: AsyncClient):
        payload = {"event": "payment.captured", "payload": {}}
        response = await client.post(
            "/api/v1/webhooks/razorpay",
            json=payload,
        )
        assert response.status_code == 400
        assert "Missing" in response.json()["detail"]

    async def test_webhook_invalid_signature(self, client: AsyncClient):
        payload = json.dumps({"event": "payment.captured"}).encode()
        response = await client.post(
            "/api/v1/webhooks/razorpay",
            content=payload,
            headers={
                "Content-Type": "application/json",
                "X-Razorpay-Signature": "invalidsignature",
            },
        )
        assert response.status_code == 400
        assert "Invalid" in response.json()["detail"]

    async def test_webhook_valid_payment_captured(
        self, client: AsyncClient, db_session, test_user, test_tenant
    ):
        from app.models.order import Order, OrderStatus

        # Create a pending order with a fake razorpay_order_id
        rp_order_id = f"order_test_{uuid.uuid4().hex[:12]}"
        order = Order(
            tenant_id=test_tenant.id,
            user_id=test_user.id,
            status=OrderStatus.pending,
            total_amount=500.0,
            razorpay_order_id=rp_order_id,
        )
        db_session.add(order)
        await db_session.commit()

        webhook_payload = {
            "event": "payment.captured",
            "payload": {
                "payment": {
                    "entity": {
                        "id": f"pay_test_{uuid.uuid4().hex[:12]}",
                        "order_id": rp_order_id,
                        "amount": 50000,
                        "currency": "INR",
                        "status": "captured",
                    }
                }
            },
        }
        body = json.dumps(webhook_payload).encode()
        signature = self._make_signature(body)

        with patch("app.tasks.invoice.generate_invoice.delay"), \
             patch("app.tasks.stock_sync.sync_stock.delay"), \
             patch("app.tasks.email.send_receipt_email.delay"):
            response = await client.post(
                "/api/v1/webhooks/razorpay",
                content=body,
                headers={
                    "Content-Type": "application/json",
                    "X-Razorpay-Signature": signature,
                },
            )

        assert response.status_code == 200
        assert response.json()["status"] == "ok"

        # Verify order was updated
        await db_session.refresh(order)
        assert order.status == OrderStatus.paid

    async def test_webhook_unknown_event_ignored(self, client: AsyncClient):
        payload = json.dumps({"event": "subscription.created"}).encode()
        signature = self._make_signature(payload)

        response = await client.post(
            "/api/v1/webhooks/razorpay",
            content=payload,
            headers={
                "Content-Type": "application/json",
                "X-Razorpay-Signature": signature,
            },
        )
        assert response.status_code == 200
