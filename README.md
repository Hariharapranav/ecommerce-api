# E-Commerce API

> A production-grade, multi-tenant REST API for e-commerce — built with **FastAPI**, **PostgreSQL**, **Redis**, **Celery**, and **Razorpay**.

[![CI](https://github.com/your-username/ecommerce-api/actions/workflows/ci.yml/badge.svg)](https://github.com/your-username/ecommerce-api/actions)

---

## ✨ Features

| Feature | Details |
|---|---|
| **Multi-Tenancy** | Shared schema with `tenant_id` isolation |
| **Auth** | JWT (access + refresh tokens), bcrypt passwords |
| **Product Catalogue** | Categories, search, pagination, JSONB images |
| **Cart** | Add/update/remove items, stock validation |
| **Orders** | Full lifecycle: pending → paid → fulfilled |
| **Razorpay** | Checkout initiation + webhook-driven confirmation |
| **Inventory** | Reservation, deduction, low-stock alerts |
| **Celery Tasks** | PDF invoices (ReportLab), stock sync, Resend emails |
| **Docker** | Multi-stage build, non-root user, health checks |
| **CI/CD** | GitHub Actions → Render auto-deploy |

---

## 🏗️ Architecture

```
Client
  │
  ▼
FastAPI (Uvicorn) ──→ PostgreSQL
  │
  ├── Razorpay Webhook
  │         │
  │         ▼
  │    Celery Workers (Redis broker)
  │         ├── generate_invoice   → PDF (ReportLab)
  │         ├── sync_stock         → DB deduction
  │         └── send_receipt_email → Resend API
  │
  └── Redis (broker + result backend)
```

---

## 🚀 Quick Start (Local)

### Prerequisites
- Docker + Docker Compose
- OR: Python 3.11+, PostgreSQL 15, Redis 7

### With Docker (Recommended)

```bash
# 1. Clone and enter
git clone https://github.com/your-username/ecommerce-api.git
cd ecommerce-api

# 2. Configure environment
cp .env.example .env
# Edit .env with your Razorpay keys, Resend API key, etc.

# 3. Start all services
docker compose up --build

# 4. Run migrations (in separate terminal)
docker compose exec api alembic upgrade head
```

Visit **http://localhost:8000/docs** for the interactive Swagger UI.

### Without Docker

```bash
# 1. Create virtual environment
python -m venv venv
source venv/bin/activate  # Windows: venv\Scripts\activate

# 2. Install dependencies
pip install -r requirements.txt

# 3. Configure environment
cp .env.example .env
# Edit DATABASE_URL and REDIS_URL to point to local instances

# 4. Run migrations
alembic upgrade head

# 5. Start API
uvicorn app.main:app --reload --port 8000

# 6. Start Celery worker (in separate terminal)
celery -A app.tasks.celery_app.celery_app worker --loglevel=info -Q default,invoice,stock,email
```

---

## 📖 API Flow

### 1. Create Tenant
```bash
POST /api/v1/tenants/
{"name": "My Store", "slug": "my-store"}
```

### 2. Register & Login
```bash
POST /api/v1/auth/register
{"email": "user@example.com", "password": "secure123", "tenant_slug": "my-store"}

POST /api/v1/auth/token?tenant_slug=my-store
{"email": "user@example.com", "password": "secure123"}
# → returns { access_token, refresh_token }
```

### 3. Create Products (admin)
```bash
POST /api/v1/products/
Authorization: Bearer <admin_token>
{"name": "Widget Pro", "slug": "widget-pro", "price": 999.00}

# Set inventory
PUT /api/v1/inventory/{product_id}
{"quantity": 100}
```

### 4. Cart → Order → Payment
```bash
# Add to cart
POST /api/v1/cart/items
{"product_id": "...", "quantity": 2}

# Create order (reserves inventory + creates Razorpay order)
POST /api/v1/orders/
{"shipping_address": "123 Main St"}
# → returns { id, razorpay_order_id, total_amount }

# Get Razorpay checkout details
GET /api/v1/payments/order/{order_id}
# → { razorpay_order_id, razorpay_key_id, amount }

# After Razorpay JS checkout completes, verify payment
POST /api/v1/payments/verify
{"razorpay_order_id": "...", "razorpay_payment_id": "...", "razorpay_signature": "..."}
```

### 5. Webhook (automatic from Razorpay)
```
POST /api/v1/webhooks/razorpay
X-Razorpay-Signature: <hmac>
→ Marks order paid
→ Enqueues: invoice generation, stock sync, email receipt
```

---

## 🧪 Tests

```bash
# With Docker
docker compose run --rm api pytest -v --cov=app tests/

# Without Docker
pytest tests/ -v --cov=app --cov-report=term-missing
```

---

## 📊 Monitoring

- **Swagger UI**: http://localhost:8000/docs
- **ReDoc**: http://localhost:8000/redoc
- **Celery Flower**: http://localhost:5555
- **Health Check**: http://localhost:8000/health

---

## 🚢 Deployment (Render)

1. Push to GitHub
2. Connect repo to Render
3. Render reads `render.yaml` — auto-creates web service, worker, Postgres, Redis
4. Set secrets in Render dashboard: `RAZORPAY_*`, `RESEND_*`
5. GitHub Actions CI runs on every PR; deploy hook fires on `main` push

---

## 📁 Project Structure

```
ecommerce-api/
├── app/
│   ├── main.py              # FastAPI app factory
│   ├── config.py            # Pydantic settings
│   ├── database.py          # Async SQLAlchemy
│   ├── dependencies.py      # FastAPI Depends
│   ├── models/              # SQLAlchemy ORM models
│   ├── schemas/             # Pydantic I/O schemas
│   ├── routers/             # 8 API routers
│   ├── services/            # Business logic
│   └── tasks/               # Celery async tasks
├── alembic/                 # DB migrations
├── tests/                   # pytest test suite
├── .github/workflows/       # CI + Deploy
├── docker-compose.yml
├── Dockerfile
├── render.yaml
└── requirements.txt
```

---

## 🔑 Environment Variables

See [`.env.example`](.env.example) for the full list.

| Variable | Description |
|---|---|
| `DATABASE_URL` | PostgreSQL async connection string |
| `REDIS_URL` | Redis connection string |
| `JWT_SECRET` | Secret key for JWT signing |
| `RAZORPAY_KEY_ID` | Razorpay API key |
| `RAZORPAY_KEY_SECRET` | Razorpay secret |
| `RAZORPAY_WEBHOOK_SECRET` | Webhook HMAC secret |
| `RESEND_API_KEY` | Resend email API key (optional) |
