import math
import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.dependencies import get_current_active_user, paginate, require_admin
from app.models.cart import Cart
from app.models.order import Order, OrderStatus
from app.models.user import User
from app.schemas.order import OrderCreate, OrderListResponse, OrderResponse
from app.services.inventory_service import release_inventory, reserve_inventory
from app.services.order_service import create_order_from_cart
from app.services.payment_service import create_razorpay_order

router = APIRouter(prefix="/orders", tags=["Orders"])


@router.post("/", response_model=OrderResponse, status_code=status.HTTP_201_CREATED)
async def create_order(
    payload: OrderCreate,
    current_user: Annotated[User, Depends(get_current_active_user)],
    db: AsyncSession = Depends(get_db),
):
    """
    Create an order from the current cart.
    Reserves inventory and initiates a Razorpay order.
    """
    order = await create_order_from_cart(
        db, current_user.id, current_user.tenant_id, payload.shipping_address
    )
    if not order:
        raise HTTPException(
            status_code=400,
            detail="Cart is empty or contains unavailable products",
        )

    # Reserve inventory
    items_for_reservation = [
        {"product_id": item.product_id, "quantity": item.quantity}
        for item in order.items
        if item.product_id
    ]
    reserved = await reserve_inventory(db, items_for_reservation)
    if not reserved:
        await db.rollback()
        raise HTTPException(
            status_code=400,
            detail="Insufficient stock for one or more items",
        )

    # Create Razorpay order
    try:
        rp_order = create_razorpay_order(
            amount_inr=float(order.total_amount),
            receipt=str(order.id)[:40],
        )
        order.razorpay_order_id = rp_order["id"]
    except Exception as e:
        await db.rollback()
        raise HTTPException(status_code=502, detail=f"Payment gateway error: {str(e)}")

    # Clear cart
    cart_result = await db.execute(
        select(Cart).where(Cart.user_id == current_user.id)
    )
    cart = cart_result.scalar_one_or_none()
    if cart:
        for item in list(cart.items):
            await db.delete(item)

    await db.commit()
    await db.refresh(order)
    return order


@router.get("/", response_model=OrderListResponse)
async def list_orders(
    current_user: Annotated[User, Depends(get_current_active_user)],
    db: AsyncSession = Depends(get_db),
    page: int = Query(1, ge=1),
    size: int = Query(20, ge=1, le=100),
):
    """List current user's orders (admins see all tenant orders)."""
    from app.models.user import UserRole

    pagination = paginate(page, size)
    base_filter = [Order.tenant_id == current_user.tenant_id]
    if current_user.role != UserRole.admin:
        base_filter.append(Order.user_id == current_user.id)

    count_result = await db.execute(
        select(func.count()).select_from(Order).where(*base_filter)
    )
    total = count_result.scalar_one()

    result = await db.execute(
        select(Order)
        .where(*base_filter)
        .offset(pagination["offset"])
        .limit(pagination["limit"])
        .order_by(Order.created_at.desc())
    )
    orders = result.scalars().all()

    return OrderListResponse(
        items=orders,
        total=total,
        page=page,
        size=size,
        pages=math.ceil(total / size) if total > 0 else 0,
    )


@router.get("/{order_id}", response_model=OrderResponse)
async def get_order(
    order_id: uuid.UUID,
    current_user: Annotated[User, Depends(get_current_active_user)],
    db: AsyncSession = Depends(get_db),
):
    """Get order details by ID."""
    from app.models.user import UserRole

    result = await db.execute(
        select(Order).where(Order.id == order_id, Order.tenant_id == current_user.tenant_id)
    )
    order = result.scalar_one_or_none()
    if not order:
        raise HTTPException(status_code=404, detail="Order not found")
    # Non-admins can only see their own orders
    if current_user.role != UserRole.admin and order.user_id != current_user.id:
        raise HTTPException(status_code=403, detail="Access denied")
    return order


@router.post("/{order_id}/cancel", response_model=OrderResponse)
async def cancel_order(
    order_id: uuid.UUID,
    current_user: Annotated[User, Depends(get_current_active_user)],
    db: AsyncSession = Depends(get_db),
):
    """Cancel a pending order and release reserved inventory."""
    from app.models.user import UserRole

    result = await db.execute(
        select(Order).where(Order.id == order_id, Order.tenant_id == current_user.tenant_id)
    )
    order = result.scalar_one_or_none()
    if not order:
        raise HTTPException(status_code=404, detail="Order not found")
    if current_user.role != UserRole.admin and order.user_id != current_user.id:
        raise HTTPException(status_code=403, detail="Access denied")
    if order.status not in (OrderStatus.pending,):
        raise HTTPException(
            status_code=400,
            detail=f"Cannot cancel an order with status '{order.status}'",
        )

    order.status = OrderStatus.cancelled
    await release_inventory(db, order_id)
    await db.commit()
    await db.refresh(order)
    return order
