import uuid
import logging
from typing import Optional

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.cart import Cart, CartItem
from app.models.inventory import Inventory
from app.models.order import Order, OrderItem, OrderStatus
from app.models.product import Product

logger = logging.getLogger(__name__)


async def get_or_create_cart(db: AsyncSession, user_id: uuid.UUID, tenant_id: uuid.UUID) -> Cart:
    result = await db.execute(
        select(Cart).where(Cart.user_id == user_id, Cart.tenant_id == tenant_id)
    )
    cart = result.scalar_one_or_none()
    if not cart:
        cart = Cart(user_id=user_id, tenant_id=tenant_id)
        db.add(cart)
        await db.flush()
    return cart


async def create_order_from_cart(
    db: AsyncSession,
    user_id: uuid.UUID,
    tenant_id: uuid.UUID,
    shipping_address: Optional[str] = None,
) -> Optional[Order]:
    """
    Convert a cart into a pending order.
    Validates product availability and snapshots prices.
    """
    # Fetch cart
    result = await db.execute(
        select(Cart).where(Cart.user_id == user_id, Cart.tenant_id == tenant_id)
    )
    cart = result.scalar_one_or_none()
    if not cart or not cart.items:
        return None

    total = 0.0
    order_items = []

    for cart_item in cart.items:
        product: Product = cart_item.product
        if not product or not product.is_active:
            logger.warning(f"Product {cart_item.product_id} not available")
            return None

        subtotal = float(product.price) * cart_item.quantity
        total += subtotal
        order_items.append(
            OrderItem(
                product_id=product.id,
                product_name=product.name,
                quantity=cart_item.quantity,
                unit_price=float(product.price),
            )
        )

    order = Order(
        tenant_id=tenant_id,
        user_id=user_id,
        status=OrderStatus.pending,
        total_amount=round(total, 2),
        shipping_address=shipping_address,
        items=order_items,
    )
    db.add(order)
    await db.flush()
    logger.info(f"Created order {order.id} with {len(order_items)} items, total={total}")
    return order
