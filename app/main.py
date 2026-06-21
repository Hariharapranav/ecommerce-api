import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.config import get_settings
from app.database import engine
from app.models import *  # noqa: F401,F403 — ensure all models are imported for Alembic
from app.routers import auth, cart, inventory, orders, payments, products, tenants, webhooks

settings = get_settings()

logging.basicConfig(
    level=logging.DEBUG if settings.DEBUG else logging.INFO,
    format="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
)
logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    logger.info(f"Starting {settings.APP_NAME} v{settings.APP_VERSION} [{settings.ENVIRONMENT}]")
    yield
    logger.info("Shutting down...")
    await engine.dispose()


app = FastAPI(
    title=settings.APP_NAME,
    version=settings.APP_VERSION,
    description="""
## E-Commerce API

A production-grade multi-tenant REST API with:
- 🏢 **Multi-tenancy** — tenant-isolated data via `tenant_id`
- 🔐 **JWT Authentication** — access + refresh token flow
- 🛒 **Full Shopping Flow** — products → cart → orders
- 💳 **Razorpay Payments** — checkout + webhook-driven confirmation
- 📦 **Inventory Management** — stock reservation + deduction
- ⚡ **Async Task Queue** — Celery + Redis for invoices, emails, stock sync

### Quick Start
1. Create a tenant: `POST /tenants/`
2. Register a user: `POST /auth/register`
3. Login: `POST /auth/token?tenant_slug=your-slug`
4. Use the returned JWT in the **Authorize** button above
""",
    openapi_tags=[
        {"name": "Authentication", "description": "Register, login, and token management"},
        {"name": "Tenants", "description": "Multi-tenant management"},
        {"name": "Products", "description": "Product catalogue and categories"},
        {"name": "Cart", "description": "Shopping cart operations"},
        {"name": "Orders", "description": "Order lifecycle management"},
        {"name": "Payments", "description": "Razorpay payment integration"},
        {"name": "Inventory", "description": "Stock management (admin only)"},
        {"name": "Webhooks", "description": "Razorpay webhook handlers"},
    ],
    lifespan=lifespan,
    docs_url="/docs",
    redoc_url="/redoc",
)

# ── CORS ─────────────────────────────────────────────────────────────────────
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.allowed_origins_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# ── Global Exception Handlers ─────────────────────────────────────────────────
@app.exception_handler(Exception)
async def global_exception_handler(request: Request, exc: Exception):
    logger.error(f"Unhandled exception: {exc}", exc_info=True)
    return JSONResponse(
        status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
        content={"detail": "Internal server error"},
    )

# ── Routers ───────────────────────────────────────────────────────────────────
API_PREFIX = "/api/v1"

app.include_router(auth.router, prefix=API_PREFIX)
app.include_router(tenants.router, prefix=API_PREFIX)
app.include_router(products.router, prefix=API_PREFIX)
app.include_router(cart.router, prefix=API_PREFIX)
app.include_router(orders.router, prefix=API_PREFIX)
app.include_router(payments.router, prefix=API_PREFIX)
app.include_router(inventory.router, prefix=API_PREFIX)
app.include_router(webhooks.router, prefix=API_PREFIX)


# ── Health Check ─────────────────────────────────────────────────────────────
@app.get("/health", tags=["Health"], summary="Health check")
async def health_check():
    return {
        "status": "healthy",
        "app": settings.APP_NAME,
        "version": settings.APP_VERSION,
        "environment": settings.ENVIRONMENT,
    }


@app.get("/", tags=["Health"], summary="Root")
async def root():
    return {
        "message": f"Welcome to {settings.APP_NAME}",
        "docs": "/docs",
        "redoc": "/redoc",
        "health": "/health",
    }
