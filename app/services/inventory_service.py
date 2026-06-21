import uuid
import logging
from typing import Optional

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.inventory import Inventory
from app.models.order import Order, OrderItem, OrderStatus

logger = logging.getLogger(__name__)


async def reserve_inventory(db: AsyncSession, order_items: list[dict]) -> bool:
    """
    Attempt to reserve inventory for all items atomically.
    Returns True if successful, False if any item is out of stock.
    """
    for item in order_items:
        result = await db.execute(
            select(Inventory).where(Inventory.product_id == item["product_id"]).with_for_update()
        )
        inventory = result.scalar_one_or_none()
        if not inventory:
            logger.warning(f"No inventory record for product {item['product_id']}")
            return False
        available = inventory.quantity - inventory.reserved_quantity
        if available < item["quantity"]:
            logger.warning(
                f"Insufficient stock for product {item['product_id']}: "
                f"available={available}, requested={item['quantity']}"
            )
            return False
        inventory.reserved_quantity += item["quantity"]
    return True


async def release_inventory(db: AsyncSession, order_id: uuid.UUID) -> None:
    """Release reserved inventory when an order is cancelled."""
    result = await db.execute(
        select(OrderItem).where(OrderItem.order_id == order_id)
    )
    items = result.scalars().all()
    for item in items:
        if item.product_id:
            inv_result = await db.execute(
                select(Inventory).where(Inventory.product_id == item.product_id).with_for_update()
            )
            inventory = inv_result.scalar_one_or_none()
            if inventory:
                inventory.reserved_quantity = max(0, inventory.reserved_quantity - item.quantity)
    logger.info(f"Released inventory for cancelled order {order_id}")


async def deduct_inventory(db: AsyncSession, order_id: uuid.UUID) -> None:
    """
    Permanently deduct inventory after successful payment.
    Converts reserved_quantity to actual deduction.
    """
    result = await db.execute(
        select(OrderItem).where(OrderItem.order_id == order_id)
    )
    items = result.scalars().all()
    for item in items:
        if item.product_id:
            inv_result = await db.execute(
                select(Inventory).where(Inventory.product_id == item.product_id).with_for_update()
            )
            inventory = inv_result.scalar_one_or_none()
            if inventory:
                inventory.quantity = max(0, inventory.quantity - item.quantity)
                inventory.reserved_quantity = max(0, inventory.reserved_quantity - item.quantity)
    logger.info(f"Deducted inventory for paid order {order_id}")
