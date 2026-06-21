from typing import List

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.models.tenant import Tenant
from app.schemas.user import TenantCreate, TenantResponse

router = APIRouter(prefix="/tenants", tags=["Tenants"])


@router.post("/", response_model=TenantResponse, status_code=status.HTTP_201_CREATED)
async def create_tenant(payload: TenantCreate, db: AsyncSession = Depends(get_db)):
    """Create a new tenant (public endpoint for initial setup)."""
    existing = await db.execute(select(Tenant).where(Tenant.slug == payload.slug))
    if existing.scalar_one_or_none():
        raise HTTPException(status_code=400, detail=f"Tenant slug '{payload.slug}' already taken")

    tenant = Tenant(name=payload.name, slug=payload.slug, plan=payload.plan)
    db.add(tenant)
    await db.commit()
    await db.refresh(tenant)
    return tenant


@router.get("/", response_model=List[TenantResponse])
async def list_tenants(db: AsyncSession = Depends(get_db)):
    """List all active tenants."""
    result = await db.execute(select(Tenant).where(Tenant.is_active == True).order_by(Tenant.created_at.desc()))  # noqa: E712
    return result.scalars().all()


@router.get("/{slug}", response_model=TenantResponse)
async def get_tenant(slug: str, db: AsyncSession = Depends(get_db)):
    """Get a tenant by slug."""
    result = await db.execute(select(Tenant).where(Tenant.slug == slug))
    tenant = result.scalar_one_or_none()
    if not tenant:
        raise HTTPException(status_code=404, detail="Tenant not found")
    return tenant


@router.delete("/{slug}", status_code=status.HTTP_204_NO_CONTENT)
async def deactivate_tenant(slug: str, db: AsyncSession = Depends(get_db)):
    """Soft-delete a tenant by marking as inactive."""
    result = await db.execute(select(Tenant).where(Tenant.slug == slug))
    tenant = result.scalar_one_or_none()
    if not tenant:
        raise HTTPException(status_code=404, detail="Tenant not found")
    tenant.is_active = False
    await db.commit()
