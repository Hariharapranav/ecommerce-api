import uuid
from typing import Annotated, List

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.dependencies import get_current_active_user, require_admin
from app.models.inventory import Inventory
from app.models.product import Product
from app.models.user import User
from app.schemas.cart import InventoryResponse, InventoryUpdate

router = APIRouter(prefix="/inventory", tags=["Inventory"])


@router.get("/", response_model=List[InventoryResponse])
async def list_inventory(
    current_user: Annotated[User, Depends(require_admin)],
    db: AsyncSession = Depends(get_db),
    page: int = Query(1, ge=1),
    size: int = Query(50, ge=1, le=200),
):
    """Admin: List all inventory records for the tenant."""
    offset = (page - 1) * size
    result = await db.execute(
        select(Inventory)
        .join(Product, Inventory.product_id == Product.id)
        .where(Inventory.tenant_id == current_user.tenant_id)
        .offset(offset)
        .limit(size)
        .order_by(Inventory.updated_at.desc())
    )
    items = result.scalars().all()
    return [
        InventoryResponse(
            id=inv.id,
            product_id=inv.product_id,
            quantity=inv.quantity,
            reserved_quantity=inv.reserved_quantity,
            available_quantity=inv.available_quantity,
            low_stock_threshold=inv.low_stock_threshold,
            updated_at=inv.updated_at,
        )
        for inv in items
    ]


@router.get("/low-stock", response_model=List[InventoryResponse])
async def low_stock_items(
    current_user: Annotated[User, Depends(require_admin)],
    db: AsyncSession = Depends(get_db),
):
    """Admin: List products below their low-stock threshold."""
    result = await db.execute(
        select(Inventory).where(
            Inventory.tenant_id == current_user.tenant_id,
            Inventory.quantity <= Inventory.low_stock_threshold,
        )
    )
    items = result.scalars().all()
    return [
        InventoryResponse(
            id=inv.id,
            product_id=inv.product_id,
            quantity=inv.quantity,
            reserved_quantity=inv.reserved_quantity,
            available_quantity=inv.available_quantity,
            low_stock_threshold=inv.low_stock_threshold,
            updated_at=inv.updated_at,
        )
        for inv in items
    ]


@router.get("/{product_id}", response_model=InventoryResponse)
async def get_inventory(
    product_id: uuid.UUID,
    current_user: Annotated[User, Depends(require_admin)],
    db: AsyncSession = Depends(get_db),
):
    """Admin: Get inventory for a specific product."""
    result = await db.execute(
        select(Inventory).where(
            Inventory.product_id == product_id,
            Inventory.tenant_id == current_user.tenant_id,
        )
    )
    inventory = result.scalar_one_or_none()
    if not inventory:
        raise HTTPException(status_code=404, detail="Inventory record not found")
    return InventoryResponse(
        id=inventory.id,
        product_id=inventory.product_id,
        quantity=inventory.quantity,
        reserved_quantity=inventory.reserved_quantity,
        available_quantity=inventory.available_quantity,
        low_stock_threshold=inventory.low_stock_threshold,
        updated_at=inventory.updated_at,
    )


@router.put("/{product_id}", response_model=InventoryResponse)
async def update_inventory(
    product_id: uuid.UUID,
    payload: InventoryUpdate,
    current_user: Annotated[User, Depends(require_admin)],
    db: AsyncSession = Depends(get_db),
):
    """Admin: Update stock quantity and/or low-stock threshold for a product."""
    result = await db.execute(
        select(Inventory).where(
            Inventory.product_id == product_id,
            Inventory.tenant_id == current_user.tenant_id,
        )
    )
    inventory = result.scalar_one_or_none()
    if not inventory:
        raise HTTPException(status_code=404, detail="Inventory record not found")

    inventory.quantity = payload.quantity
    if payload.low_stock_threshold is not None:
        inventory.low_stock_threshold = payload.low_stock_threshold

    await db.commit()
    await db.refresh(inventory)
    return InventoryResponse(
        id=inventory.id,
        product_id=inventory.product_id,
        quantity=inventory.quantity,
        reserved_quantity=inventory.reserved_quantity,
        available_quantity=inventory.available_quantity,
        low_stock_threshold=inventory.low_stock_threshold,
        updated_at=inventory.updated_at,
    )
