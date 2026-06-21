import uuid
from datetime import datetime
from typing import List, Optional

from pydantic import BaseModel, field_validator


class CategoryCreate(BaseModel):
    name: str
    slug: str
    parent_id: Optional[uuid.UUID] = None


class CategoryResponse(BaseModel):
    id: uuid.UUID
    tenant_id: uuid.UUID
    name: str
    slug: str
    parent_id: Optional[uuid.UUID]
    created_at: datetime

    model_config = {"from_attributes": True}


class ProductCreate(BaseModel):
    name: str
    slug: str
    description: Optional[str] = None
    price: float
    sku: Optional[str] = None
    category_id: Optional[uuid.UUID] = None
    images: List[str] = []
    is_active: bool = True

    @field_validator("price")
    @classmethod
    def price_positive(cls, v: float) -> float:
        if v <= 0:
            raise ValueError("Price must be greater than 0")
        return round(v, 2)


class ProductUpdate(BaseModel):
    name: Optional[str] = None
    description: Optional[str] = None
    price: Optional[float] = None
    sku: Optional[str] = None
    category_id: Optional[uuid.UUID] = None
    images: Optional[List[str]] = None
    is_active: Optional[bool] = None


class ProductResponse(BaseModel):
    id: uuid.UUID
    tenant_id: uuid.UUID
    category_id: Optional[uuid.UUID]
    name: str
    slug: str
    description: Optional[str]
    price: float
    sku: Optional[str]
    images: List[str]
    is_active: bool
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}


class ProductListResponse(BaseModel):
    items: List[ProductResponse]
    total: int
    page: int
    size: int
    pages: int
