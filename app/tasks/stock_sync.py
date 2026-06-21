import asyncio
import logging
import uuid

from app.tasks.celery_app import celery_app
from app.config import get_settings

logger = logging.getLogger(__name__)
settings = get_settings()


@celery_app.task(name="app.tasks.stock_sync.sync_stock", bind=True, max_retries=3)
def sync_stock(self, order_id: str) -> dict:
    """
    Permanently deduct inventory after a successful payment.
    Converts reserved_quantity deduction to actual quantity deduction.
    """
    from sqlalchemy.ext.asyncio import create_async_engine, async_sessionmaker, AsyncSession
    from app.services.inventory_service import deduct_inventory

    try:
        logger.info(f"[stock_sync] Deducting inventory for order {order_id}")
        order_uuid = uuid.UUID(order_id)

        async def run():
            engine = create_async_engine(settings.DATABASE_URL, echo=False)
            SessionLocal = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
            async with SessionLocal() as session:
                await deduct_inventory(session, order_uuid)
                await session.commit()

        loop = asyncio.new_event_loop()
        loop.run_until_complete(run())
        loop.close()

        logger.info(f"[stock_sync] Inventory deducted for order {order_id}")
        return {"status": "success", "order_id": order_id}

    except Exception as exc:
        logger.error(f"[stock_sync] Error for order {order_id}: {exc}")
        raise self.retry(exc=exc, countdown=30)
