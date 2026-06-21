import uuid
from datetime import datetime
from typing import List, Optional

from pydantic import BaseModel, field_validator


class CartItemAdd(BaseModel):
    product_id: uuid.UUID
    quantity: int = 1

    @field_validator("quantity")
    @classmethod
    def quantity_positive(cls, v: int) -> int:
        if v < 1:
            raise ValueError("Quantity must be at least 1")
        return v


class CartItemUpdate(BaseModel):
    quantity: int

    @field_validator("quantity")
    @classmethod
    def quantity_positive(cls, v: int) -> int:
        if v < 1:
            raise ValueError("Quantity must be at least 1")
        return v


class CartItemResponse(BaseModel):
    id: uuid.UUID
    product_id: uuid.UUID
    product_name: str
    quantity: int
    unit_price: float
    subtotal: float

    model_config = {"from_attributes": True}


class CartResponse(BaseModel):
    id: uuid.UUID
    user_id: uuid.UUID
    items: List[CartItemResponse]
    total_items: int
    total_amount: float
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}


class InventoryResponse(BaseModel):
    id: uuid.UUID
    product_id: uuid.UUID
    quantity: int
    reserved_quantity: int
    available_quantity: int
    low_stock_threshold: int
    updated_at: datetime

    model_config = {"from_attributes": True}


class InventoryUpdate(BaseModel):
    quantity: int
    low_stock_threshold: Optional[int] = None

    @field_validator("quantity")
    @classmethod
    def quantity_non_negative(cls, v: int) -> int:
        if v < 0:
            raise ValueError("Quantity cannot be negative")
        return v
