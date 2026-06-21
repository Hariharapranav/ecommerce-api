<div align="center">

<h1>🛒 E-Commerce API</h1>

<p>Production-grade multi-tenant REST API powering the full e-commerce lifecycle — products, cart, orders, payments, inventory, and async task pipelines.</p>

<p>
  <img src="https://img.shields.io/badge/Python-3.11-3776AB?style=for-the-badge&logo=python&logoColor=white"/>
  <img src="https://img.shields.io/badge/FastAPI-0.111-009688?style=for-the-badge&logo=fastapi&logoColor=white"/>
  <img src="https://img.shields.io/badge/PostgreSQL-15-4169E1?style=for-the-badge&logo=postgresql&logoColor=white"/>
  <img src="https://img.shields.io/badge/Redis-7-DC382D?style=for-the-badge&logo=redis&logoColor=white"/>
  <img src="https://img.shields.io/badge/Celery-5.4-37814A?style=for-the-badge&logo=celery&logoColor=white"/>
</p>

<p>
  <img src="https://img.shields.io/badge/Razorpay-Integrated-02042B?style=for-the-badge&logo=razorpay&logoColor=white"/>
  <img src="https://img.shields.io/badge/Docker-Containerized-2496ED?style=for-the-badge&logo=docker&logoColor=white"/>
  <img src="https://img.shields.io/badge/Render-Deployed-46E3B7?style=for-the-badge&logo=render&logoColor=white"/>
  <img src="https://img.shields.io/badge/GitHub_Actions-CI%2FCD-2088FF?style=for-the-badge&logo=githubactions&logoColor=white"/>
</p>

</div>

---

## Tech Stack

| Layer | Technology |
|---|---|
| **Framework** | FastAPI + Uvicorn (async) |
| **Database** | PostgreSQL 15 + SQLAlchemy 2.0 (async) + Alembic |
| **Cache / Broker** | Redis 7 |
| **Task Queue** | Celery 5 + Flower (monitoring) |
| **Auth** | JWT (access + refresh) + bcrypt |
| **Payments** | Razorpay SDK + HMAC-SHA256 webhook verification |
| **Email** | Resend API (console mock if no key) |
| **PDF** | ReportLab |
| **Containerization** | Docker + Docker Compose |
| **CI/CD** | GitHub Actions → Render Deploy Hook |
| **Hosting** | Render (Web + Worker + Postgres + Redis) |

---

## Architecture

```
Client Request
      │
      ▼
 FastAPI App  ──────────────── PostgreSQL
      │
      ├── /auth          JWT register, login, refresh
      ├── /tenants       Multi-tenant management
      ├── /products      Catalogue, categories, search
      ├── /cart          Cart CRUD + stock check
      ├── /orders        Order lifecycle + Razorpay init
      ├── /payments      Checkout details + verify
      ├── /inventory     Stock management (admin)
      └── /webhooks ──── Razorpay payment.captured
                              │
                              ▼
                    Celery Workers (Redis broker)
                         ├── 📄 PDF Invoice (ReportLab)
                         ├── 📦 Stock Deduction
                         └── 📧 Email Receipt (Resend)
```

---

## Folder Structure

```
ecommerce-api/
│
├── app/
│   ├── main.py              # App factory, CORS, routers
│   ├── config.py            # Pydantic settings (.env)
│   ├── database.py          # Async SQLAlchemy engine
│   ├── dependencies.py      # JWT auth, tenant resolver, pagination
│   │
│   ├── models/              # SQLAlchemy ORM models
│   │   ├── tenant.py
│   │   ├── user.py
│   │   ├── product.py       # Product + Category
│   │   ├── cart.py          # Cart + CartItem
│   │   ├── order.py         # Order + OrderItem
│   │   └── inventory.py
│   │
│   ├── schemas/             # Pydantic v2 I/O schemas
│   │   ├── user.py
│   │   ├── product.py
│   │   ├── cart.py
│   │   ├── order.py
│   │   └── payment.py
│   │
│   ├── routers/             # FastAPI route handlers
│   │   ├── auth.py
│   │   ├── tenants.py
│   │   ├── products.py
│   │   ├── cart.py
│   │   ├── orders.py
│   │   ├── inventory.py
│   │   ├── payments.py
│   │   └── webhooks.py
│   │
│   ├── services/            # Business logic
│   │   ├── auth_service.py
│   │   ├── payment_service.py
│   │   ├── order_service.py
│   │   └── inventory_service.py
│   │
│   └── tasks/               # Celery async tasks
│       ├── celery_app.py
│       ├── invoice.py
│       ├── stock_sync.py
│       └── email.py
│
├── alembic/                 # DB migrations
│   ├── env.py
│   └── versions/
│       └── 001_initial.py
│
├── tests/                   # pytest async test suite
│   ├── conftest.py
│   ├── test_auth.py
│   ├── test_products.py
│   ├── test_cart.py
│   └── test_webhooks.py
│
├── .github/workflows/
│   ├── ci.yml               # Lint + test on PR
│   └── deploy.yml           # Auto-deploy on main push
│
├── Dockerfile               # Multi-stage production image
├── docker-compose.yml       # Local dev stack
├── render.yaml              # Render infra-as-code
├── alembic.ini
├── pyproject.toml           # ruff + pytest config
├── requirements.txt
└── .env.example
```

---

## API Endpoints

| Method | Endpoint | Description |
|---|---|---|
| `POST` | `/api/v1/tenants/` | Create a tenant |
| `POST` | `/api/v1/auth/register` | Register user |
| `POST` | `/api/v1/auth/token` | Login → get JWT |
| `POST` | `/api/v1/auth/refresh` | Refresh tokens |
| `GET` | `/api/v1/products/` | List products (search, filter, paginate) |
| `POST` | `/api/v1/products/` | Create product (admin) |
| `GET` | `/api/v1/cart/` | Get current cart |
| `POST` | `/api/v1/cart/items` | Add item to cart |
| `POST` | `/api/v1/orders/` | Place order from cart |
| `GET` | `/api/v1/payments/order/{id}` | Get Razorpay checkout details |
| `POST` | `/api/v1/payments/verify` | Verify payment signature |
| `POST` | `/api/v1/webhooks/razorpay` | Razorpay webhook handler |
| `GET` | `/api/v1/inventory/low-stock` | Low stock alert (admin) |

> Full interactive docs at **`/docs`**

---

## Quick Start

```bash
# 1. Clone
git clone https://github.com/Hariharapranav/ecommerce-api.git
cd ecommerce-api

# 2. Configure
cp .env.example .env
# Fill in JWT_SECRET, RAZORPAY_*, RESEND_API_KEY

# 3. Run
docker compose up --build

# 4. Migrate
docker compose exec api alembic upgrade head

# 5. Explore
open http://localhost:8000/docs
```

---

## Environment Variables

| Variable | Description |
|---|---|
| `DATABASE_URL` | PostgreSQL async connection string |
| `REDIS_URL` | Redis connection string |
| `JWT_SECRET` | Secret key for signing JWT tokens |
| `RAZORPAY_KEY_ID` | Razorpay API key (test or live) |
| `RAZORPAY_KEY_SECRET` | Razorpay secret |
| `RAZORPAY_WEBHOOK_SECRET` | Webhook HMAC secret |
| `RESEND_API_KEY` | Resend email API key (optional) |
| `RESEND_FROM_EMAIL` | Sender email address |

---

## Payment Flow

```
1. POST /orders/              → creates order + Razorpay order
2. GET  /payments/order/{id}  → get razorpay_order_id + key_id
3. [Razorpay JS SDK on client handles payment modal]
4. POST /payments/verify      → verify HMAC signature → mark paid
          OR
   Razorpay fires webhook → POST /webhooks/razorpay → mark paid
5. Celery tasks fire automatically:
   ├── PDF invoice generated
   ├── Inventory permanently deducted
   └── Email receipt sent
```

---

## Running Tests

```bash
docker compose exec postgres psql -U postgres -c "CREATE DATABASE ecommerce_test_db;"
docker compose run --rm api pytest tests/ -v --cov=app
```

---

<div align="center">
  <sub>Built with FastAPI · PostgreSQL · Redis · Celery · Razorpay · Docker · Render</sub>
</div>
