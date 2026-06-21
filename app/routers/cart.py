import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.dependencies import get_current_active_user
from app.models.cart import Cart, CartItem
from app.models.inventory import Inventory
from app.models.product import Product
from app.models.user import User
from app.schemas.cart import CartItemAdd, CartItemResponse, CartItemUpdate, CartResponse
from app.services.order_service import get_or_create_cart

router = APIRouter(prefix="/cart", tags=["Cart"])


def _build_cart_response(cart: Cart) -> CartResponse:
    items = []
    total = 0.0
    for item in cart.items:
        subtotal = float(item.unit_price) * item.quantity
        total += subtotal
        items.append(
            CartItemResponse(
                id=item.id,
                product_id=item.product_id,
                product_name=item.product.name if item.product else "Unknown",
                quantity=item.quantity,
                unit_price=float(item.unit_price),
                subtotal=subtotal,
            )
        )
    return CartResponse(
        id=cart.id,
        user_id=cart.user_id,
        items=items,
        total_items=sum(i.quantity for i in cart.items),
        total_amount=round(total, 2),
        created_at=cart.created_at,
        updated_at=cart.updated_at,
    )


@router.get("/", response_model=CartResponse)
async def get_cart(
    current_user: Annotated[User, Depends(get_current_active_user)],
    db: AsyncSession = Depends(get_db),
):
    """Get the current user's cart."""
    cart = await get_or_create_cart(db, current_user.id, current_user.tenant_id)
    await db.commit()
    return _build_cart_response(cart)


@router.post("/items", response_model=CartResponse, status_code=status.HTTP_201_CREATED)
async def add_item(
    payload: CartItemAdd,
    current_user: Annotated[User, Depends(get_current_active_user)],
    db: AsyncSession = Depends(get_db),
):
    """Add a product to the cart. If already present, increments quantity."""
    # Validate product exists and belongs to tenant
    prod_result = await db.execute(
        select(Product).where(
            Product.id == payload.product_id,
            Product.tenant_id == current_user.tenant_id,
            Product.is_active == True,  # noqa: E712
        )
    )
    product = prod_result.scalar_one_or_none()
    if not product:
        raise HTTPException(status_code=404, detail="Product not found or unavailable")

    # Check inventory
    inv_result = await db.execute(
        select(Inventory).where(Inventory.product_id == product.id)
    )
    inventory = inv_result.scalar_one_or_none()
    if inventory and inventory.available_quantity < payload.quantity:
        raise HTTPException(
            status_code=400,
            detail=f"Insufficient stock. Available: {inventory.available_quantity}",
        )

    cart = await get_or_create_cart(db, current_user.id, current_user.tenant_id)

    # Check if product already in cart
    existing_item = next((i for i in cart.items if i.product_id == payload.product_id), None)
    if existing_item:
        existing_item.quantity += payload.quantity
    else:
        cart.items.append(
            CartItem(
                cart_id=cart.id,
                product_id=product.id,
                quantity=payload.quantity,
                unit_price=product.price,
            )
        )

    await db.commit()
    await db.refresh(cart)
    return _build_cart_response(cart)


@router.put("/items/{item_id}", response_model=CartResponse)
async def update_item(
    item_id: uuid.UUID,
    payload: CartItemUpdate,
    current_user: Annotated[User, Depends(get_current_active_user)],
    db: AsyncSession = Depends(get_db),
):
    """Update the quantity of a cart item."""
    result = await db.execute(
        select(CartItem).join(Cart).where(
            CartItem.id == item_id,
            Cart.user_id == current_user.id,
        )
    )
    item = result.scalar_one_or_none()
    if not item:
        raise HTTPException(status_code=404, detail="Cart item not found")
    item.quantity = payload.quantity
    await db.commit()

    cart_result = await db.execute(select(Cart).where(Cart.user_id == current_user.id))
    cart = cart_result.scalar_one()
    return _build_cart_response(cart)


@router.delete("/items/{item_id}", status_code=status.HTTP_204_NO_CONTENT)
async def remove_item(
    item_id: uuid.UUID,
    current_user: Annotated[User, Depends(get_current_active_user)],
    db: AsyncSession = Depends(get_db),
):
    """Remove a single item from the cart."""
    result = await db.execute(
        select(CartItem).join(Cart).where(
            CartItem.id == item_id,
            Cart.user_id == current_user.id,
        )
    )
    item = result.scalar_one_or_none()
    if not item:
        raise HTTPException(status_code=404, detail="Cart item not found")
    await db.delete(item)
    await db.commit()


@router.delete("/", status_code=status.HTTP_204_NO_CONTENT)
async def clear_cart(
    current_user: Annotated[User, Depends(get_current_active_user)],
    db: AsyncSession = Depends(get_db),
):
    """Clear all items from the cart."""
    result = await db.execute(select(Cart).where(Cart.user_id == current_user.id))
    cart = result.scalar_one_or_none()
    if cart:
        for item in list(cart.items):
            await db.delete(item)
        await db.commit()
