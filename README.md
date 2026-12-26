# SRMS — Smart Revenue Management System

> An omnichannel revenue intelligence and multi-tenant SaaS platform for SMEs and E-commerce sellers (Shopee, TikTok Shop, POS/KiotViet) — uncovering true net profit after hidden fees and turning transactional data into closed-loop AI business actions.

![Status](https://img.shields.io/badge/status-production--ready-green)
![Backend](https://img.shields.io/badge/backend-FastAPI%20%28Python%203.11%2B%29-009688)
![Frontend](https://img.shields.io/badge/frontend-React%2018%20%2B%20Vite%20%2B%20TS-blue)
![Database](https://img.shields.io/badge/database-MySQL%208.0%2B%20%2F%20TiDB%20Cloud-orange)
![Security](https://img.shields.io/badge/auth-JWT%20%2B%20Google%20OAuth%20%2B%205--Role%20RBAC-purple)

---

## Table of Contents

- [Problem Statement & Objectives](#problem-statement--objectives)
- [Key Features](#key-features)
- [System Architecture](#system-architecture)
- [Tech Stack](#tech-stack)
- [Role-Based Access Control (RBAC)](#role-based-access-control-rbac)
- [Authentication & Multi-Tenant Onboarding](#authentication--multi-tenant-onboarding)
- [Security Hardening](#security-hardening)
- [Installation & Getting Started](#installation--getting-started)
- [Directory Structure](#directory-structure)
- [Core Business Rules](#core-business-rules)
- [Screenshots](#screenshots)
- [Author](#author)

---

## Problem Statement & Objectives

Small and medium-sized retail and e-commerce businesses generate vast quantities of daily sales data across marketplaces (Shopee, TikTok Shop) and offline POS systems, yet struggle to see their real bottom line:
* **Hidden Marketplace Fees:** Gross GMV looks healthy while platform commission, payment fees, seller shipping subsidies, vouchers, and affiliate fees silently erode margins ("bleeding orders").
* **Passive Reporting:** Traditional dashboards only show past numbers without flagging stockout risks, dead stock, or churning VIP customers.
* **Disconnected Execution:** Managers have to jump between spreadsheets and ERP tools to reprice items, launch retention vouchers, or audit inventory.

**SRMS** closes the entire operational loop:

```
Omnichannel Orders (Shopee / TikTok / POS) → True Net Profit Waterfall → AI Insights & Copilot → 1-Click Action Execution → Post-Action Impact Measurement
```

---

## Key Features

### 💰 Omnichannel Excel/CSV Import & True Net Profit Waterfall
Import real order spreadsheets from **Shopee**, **TikTok Shop**, or **KiotViet / POS** in 1 click (with built-in sample template download and dry-run preview). SRMS automatically maps columns, detects hidden fees, and computes a **True Net Profit Waterfall**:
`GMV → (-) Discounts & Vouchers → (-) COGS → (-) Platform, Shipping & Affiliate Fees → True Net Profit & Real Margin %` (automatically flagging negative-margin "bleeding orders").

### 📊 Executive Revenue Dashboard & Multi-Dimensional Analytics
Real-time KPIs (Total Revenue, True Net Profit, Profit Margin %, Total Orders, AOV) with period-over-period comparisons, dynamic trend charts (7/30/90 days), channel breakdown, category mix, and Top SKU profitability rankings.

### 🤖 AI Business Copilot & Closed-Loop Recommendation Engine
* **AI Business Copilot:** Floating natural-language assistant grounded in your live workspace database (powered by Google Gemini API when `GEMINI_API_KEY` is configured, with an intelligent deterministic local analytics fallback).
* **Actionable AI Insights:** Auto-detects stockout risks, dead stock, bleeding SKUs, and at-risk VIP segments. Managers can **Apply** actions (e.g., safe repricing above cost floor, targeted retention vouchers) or **Dismiss** with full audit trails, then benchmark pre- vs. post-action revenue impact.

### 🔮 Revenue Forecasting & Walk-Forward Prediction Bands
Projects 7-day, 30-day, and next-month sales using a continuous zero-filled daily calendar series, Exponentially Weighted Moving Average (EWMA) with Day-of-Week seasonality, and 1-step-ahead walk-forward out-of-sample backtest RMSE (scaling cumulative period uncertainty with estimated lag-1 error autocorrelation).

### 👥 Customer Analytics & RFM Segmentation
Clusters customers algorithmically via RFM scoring into *Champions, Loyal, Potential Loyalists, Recent, At Risk,* and *Lost* segments, with full order history timelines and VIP tracking.

### 🛍️ Multi-Tenant SaaS & ACID Order Lifecycle
* **Workspace Isolation (Fail-Closed):** Every registered store (via email/password or Gmail OAuth) receives a strictly isolated multi-tenant workspace. All 15 strict tenant-scoped tables (`users`, `suppliers`, `products`, `customers`, `customer_segments`, `orders`, `promotions`, `recommendations`, `activity_logs`, `notifications`, `import_batches`, `inventory_transactions`, `price_history`, `revenue_daily`, `system_settings`) carry `workspace_id` (`NOT NULL`, indexed FK → `workspaces.id`), with composite primary keys on `revenue_daily(workspace_id, date)` and `system_settings(workspace_id, key)`. `categories` and `brands` use nullable `workspace_id` (`NULL` = shared global standard taxonomy; non-null = tenant-private, editable/deletable only by its owning workspace), while child tables (`order_details`, `payments`, `product_images`, `promotion_products`) inherit isolation via their tenant-scoped parent. A centralized SQLAlchemy ORM guard (`app/tenant.py`) enforces `workspace_id` on every `SELECT`/`UPDATE`/`DELETE` (refusing unscoped queries fail-closed with `TenantContextMissingError`) and auto-assigns/validates `workspace_id` on `INSERT`.
* **Safe Legacy Migration (No Demo Backfill):** `ensure_schema_upgrades()` derives `workspace_id` deterministically from parent tables and never silently dumps unowned legacy rows into demo workspace `#1`. If unowned rows remain, `MIGRATION_ORPHAN_POLICY=fail` (default) halts with per-table orphan counts, or `MIGRATION_ORPHAN_POLICY=quarantine` isolates them into the non-loginable `system-quarantine-orphans` workspace.
* **TiDB Cloud Note (`render.yaml` port 4000):** On fresh TiDB Cloud databases, `Base.metadata.create_all()` creates the composite PKs directly. On an *existing* legacy TiDB clustered-index table, `ALTER TABLE ... DROP PRIMARY KEY, ADD PRIMARY KEY (...)` is not supported in-place by TiDB — a shadow-table create/copy/rename migration is required.
* **ACID Orders & Inventory Velocity:** Full `Pending → Completed → Refunded / Cancelled` lifecycle with atomic inventory deduction/restoration, workspace-scoped `revenue_daily` aggregation (including past-date refund reversal), run-out horizon alerts, and immutable audit logs.

### 🌐 10-Language Global Localization & Account Preferences
Instant zero-reload interface switching across **10 global & APAC languages** (`English`, `Tiếng Việt`, `简体中文`, `日本語`, `한국어`, `ภาษาไทย`, `Bahasa Indonesia`, `Français`, `Español`, `Deutsch`) with crisp inline SVG national flags, configurable financial number notation (Compact vs. Full Accounting), and full user profile/avatar management.

---

## System Architecture

```
┌─────────────────────────────┐        HTTPS REST API (JSON)        ┌──────────────────────────────┐
│          Frontend           │  ────────────────────────────────►  │           Backend            │
│   React 18 + Vite + TS      │  ◄────────────────────────────────  │     FastAPI (Python 3.11+)   │
│   (Vercel / localhost:5173) │  JWT Bearer + Google Identity (GIS) │    (Render / localhost:8000) │
└─────────────────────────────┘                                     └──────────────┬───────────────┘
                                                                                   │ SQLAlchemy ORM
                                                                                   ▼
                                                                    ┌──────────────────────────────┐
                                                                    │   MySQL 8.0+ / TiDB Cloud    │
                                                                    │  (Multi-Tenant Relational DB)│
                                                                    └──────────────────────────────┘
```

---

## Tech Stack

| Layer | Technologies & Libraries |
|---|---|
| **Frontend** | React 18, Vite, TypeScript, Tailwind CSS, Lucide Icons, Recharts, Axios |
| **Backend** | FastAPI, Python 3.11+, SQLAlchemy 2.0, Pydantic v2, Pandas, OpenPyXL, Uvicorn |
| **Authentication** | JWT (HS256 + `bcrypt`), Google OAuth 2.0 / Google Identity Services (`POST /api/auth/google`), 5-Role RBAC |
| **AI / Analytics** | Google Gemini API (optional) + deterministic RFM, SMA Forecast & Rule Engine |
| **Database** | MySQL 8.0+ / TiDB Cloud Serverless (InnoDB, TLS support, auto-seeding RBAC roles on startup) |
| **Deployment** | Render (`render.yaml`) + Vercel (`vercel.json`) with zero committed secrets |

---

## Role-Based Access Control (RBAC)

Strict permissions are enforced on both the React UI and every FastAPI route dependency:

| Role | Permitted Actions & Capabilities |
|---|---|
| **Admin** | Full workspace ownership: user & role management, audit logs, workspace settings, imports, pricing, orders, inventory, promotions, and executive analytics. |
| **Director** | Executive oversight: dashboards, revenue/product/customer analytics, forecasts, AI insights, Copilot, and activity logs. |
| **Manager** | Operational leadership: analytics, forecasts, AI recommendations execution, price adjustments, inventory updates, order imports, and promotions. |
| **Staff** | Sales & checkout: customer registration, order creation, completing orders. Restricted from confidential analytics, unit price tampering, and refunds (`403 Forbidden`). |
| **Customer Service** | Support & retention: customer profiles, RFM segments, order lookup, and customer-facing support workflows. |

---

## Authentication & Multi-Tenant Onboarding

SRMS supports 3 seamless ways to get started on `/login`:
1. **Google OAuth 2.0 (Gmail Sign-In / Sign-Up):** Verifies Google Identity Services ID Tokens server-side (`POST /api/auth/google`), automatically provisioning an isolated SaaS **Workspace** + **Admin** owner account for first-time users or signing returning users into their existing workspace.
2. **Email & Password Registration (`POST /api/register` & `POST /api/login`):** Create a custom store workspace directly from the **New workspace** tab.
3. **1-Click Role Preview (`POST /api/demo-login`):** Instantly explore any of the 5 RBAC roles inside the demo workspace.

---

## Security Hardening

* **Fail-Closed Multi-Tenant ORM Guard:** SQLAlchemy `do_orm_execute` + `before_flush` listeners (`app/tenant.py`) inject tenant `WHERE` predicates and `with_loader_criteria` on every tenant-scoped table, block unscoped queries, and prevent cross-tenant inserts. Verified by automated two-workspace `pytest` isolation tests (Workspace A never sees Workspace B on any `GET`, and cross-tenant write/update/delete by ID returns `404`).
* **Workspace Secret Hygiene & Copilot Isolation:** `GET /api/settings` never returns `geminiApiKey` or `telegramBotToken` (only boolean `*Configured` flags), logs every settings change to `activity_logs`, and Copilot uses strictly the calling workspace's context and Gemini API key sent via the `x-goog-api-key` header (never in URL query parameters).
* **Rate Limiting Middleware:** Sliding-window per-IP rate limiting with trusted reverse-proxy hop resolution (`TRUSTED_PROXY_HOPS` / `TRUSTED_PROXIES`) and periodic stale-bucket cleanup.
* **OWASP Security Headers & Startup Fail-Fast:** `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, `Referrer-Policy`, `Permissions-Policy`, and `Strict-Transport-Security` (in production). Production mode (`APP_ENV=production`) disables Swagger/OpenAPI docs and refuses to start if `SECRET_KEY` is missing, weak (`< 32` chars), or left as the dev default.

---

## Installation & Getting Started

### Prerequisites
- **Python** >= 3.11
- **Node.js** >= 18 and **npm**
- **MySQL** >= 8.0 (or TiDB Cloud)

### 1. Quick Start (One-Click on Windows)
```bash
start.bat
```

### 2. Backend Setup (FastAPI)
```bash
cd fastapi_backend
python -m venv .venv
.\.venv\Scripts\activate
pip install -r requirements.txt

# Copy environment template and configure your local DB / optional keys
copy .env.example .env

# Optional: Seed realistic 1-year operational demo dataset
python seed.py

# Start API server (Swagger Docs at http://127.0.0.1:8000/docs in development)
uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload
```

### 3. Frontend Setup (React + Vite)
```bash
cd project
npm install
npm run dev
```
*Frontend runs at `http://localhost:5173`.*

### 4. Automated Verification Tests
```bash
cd fastapi_backend

# 1) Fast isolated SQLite test DB (never touches production/local MySQL)
.\.venv\Scripts\python.exe -m pytest -v tests

# 2) Full MySQL 8 verification via Docker (isolated test container)
docker run -d --name srms-mysql8-test -e MYSQL_ALLOW_EMPTY_PASSWORD=yes -e MYSQL_DATABASE=srms_pytest_test -p 3307:3306 mysql:8.0
# PowerShell:
$env:DATABASE_URL="mysql+pymysql://root@127.0.0.1:3307/srms_pytest_test?charset=utf8mb4"
.\.venv\Scripts\python.exe -m pytest -v tests
docker rm -f srms-mysql8-test
```

### 5. Default Seeded Demo Accounts
| Role | Email | Password |
|---|---|---|
| **Admin** | `admin@srms.com` | `password` |
| **Director** | `director@srms.com` | `password` |
| **Manager** | `manager@srms.com` | `password` |
| **Staff** | `staff1@srms.com` | `password` |
| **Customer Service** | `cs@srms.com` | `password` |

---

## Directory Structure

```
SRMS/
├── fastapi_backend/                 # FastAPI Backend (Python 3.11+)
│   ├── app/
│   │   ├── routers/                 # Modular REST routers (auth, orders, imports, analytics, ai_copilot, etc.)
│   │   ├── config.py                # Environment-driven settings (zero hardcoded secrets)
│   │   ├── database.py              # SQLAlchemy engine, idempotent schema migrations & RBAC role seeding
│   │   ├── models.py                # Multi-tenant ORM models (Workspace, User, Order, Product, RFM, etc.)
│   │   ├── security.py              # JWT/bcrypt, RBAC dependencies, RateLimit & SecurityHeaders middleware
│   │   └── main.py                  # FastAPI application entrypoint
│   ├── .env.example                 # Safe environment variable template
│   ├── seed.py                      # Realistic e-commerce demo seeder
│   ├── test_google_auth.py          # Automated Google OAuth API tests (mocked offline)
│   └── test_security.py             # Automated OWASP security & rate-limit tests
├── project/                         # React SPA (Vite + TypeScript + Tailwind)
│   ├── src/
│   │   ├── components/              # Design system, Layout, AI Copilot widget, Charts, Modals
│   │   ├── pages/                   # LoginPage (with Gmail OAuth), Dashboard, Orders, Import, Analytics, etc.
│   │   ├── services/                # Axios client & auth interceptors
│   │   └── types/                   # TypeScript domain interfaces
│   └── vercel.json                  # Vercel SPA rewrite configuration
├── render.yaml                      # Zero-secret Render Blueprint
├── start.bat                        # Windows one-click dev launcher
└── schema.sql                       # Base MySQL schema reference
```

---

## Core Business Rules

- **BR01 — Revenue Recognition:** Only orders marked as `Completed` are recognized in financial revenue and profit metrics.
- **BR02 — True Net Profit Waterfall:** `Net Profit = Final Amount - COGS - Platform Fee - Seller Shipping Fee - Affiliate Fee`.
- **BR03 — Atomicity & Stock Deduction:** Order completion and refunds execute inside atomic database transactions with `inventory_transactions` audit records.
- **BR04 — Price Floor Enforcement:** Selling prices cannot drop below unit cost (`current_price >= cost_price`), enforced on both manual edits and AI recommendation execution.
- **BR05 — Multi-Tenant Isolation:** All 15 strict tenant-scoped tables enforce `workspace_id` (`NOT NULL`, FK, indexed), `categories`/`brands` support nullable `workspace_id` (`NULL` global standard + tenant-private), with a centralized fail-closed SQLAlchemy guard (`app/tenant.py`), per-workspace background jobs (`RfmService.recalculate_all`, `RecommendationEngine.generate_for_all`), composite keys on `revenue_daily(workspace_id, date)` and `system_settings(workspace_id, key)`, and automated cross-tenant `pytest` coverage (42/42 passing on both SQLite and MySQL 8.4.3).
- **BR06 — Defensive Growth Calculation:** Trend calculations guard against zero-division (`previous > 0`), returning `null` (`N/A`) when historical baseline data is absent.

---

## Screenshots

![Dashboard Overview](docs/images/dashboard.png)

![Product Analytics](docs/images/product_analytics.png)

![AI Recommendations](docs/images/ai_recommendations.png)

---

## Author

**Nguyen Nhu Trung**  
*Full-stack SaaS & Revenue Intelligence platform built with FastAPI, React/TypeScript, and MySQL.*
