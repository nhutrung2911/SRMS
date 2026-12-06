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
- [Authentication & Gmail OAuth 2.0](#authentication--gmail-oauth-20)
- [Security Hardening](#security-hardening)
- [Installation & Getting Started](#installation--getting-started)
- [Zero-Secret Cloud Deployment](#zero-secret-cloud-deployment)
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

### 🔮 Revenue Forecasting & Confidence Intervals
Projects 7-day, 30-day, and next-month sales velocity using Simple Moving Average (SMA) and sample standard deviation ($\sigma$, with $N < 2$ safety guards) to render authentic 90% confidence intervals ($1.645\sigma$).

### 👥 Customer Analytics & RFM Segmentation
Clusters customers algorithmically via RFM scoring into *Champions, Loyal, Potential Loyalists, Recent, At Risk,* and *Lost* segments, with full order history timelines and VIP tracking.

### 🛍️ Multi-Tenant SaaS & ACID Order Lifecycle
* **Workspace Isolation:** Every registered store (via email/password or Gmail OAuth) receives a completely isolated multi-tenant workspace (`workspace_id` scoped across all queries).
* **ACID Orders & Inventory Velocity:** Full `Pending → Completed → Refunded / Cancelled` lifecycle with atomic inventory deduction/restoration, run-out horizon alerts, and immutable audit logs.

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

## Authentication & Gmail OAuth 2.0

SRMS supports 3 seamless ways to get started on `/login`:
1. **Continue / Sign up with Google (Gmail):**
   * `GET /api/auth/google/config` returns `{ enabled, client_id }` so the login page automatically renders the official Google Identity Services button when configured.
   * `POST /api/auth/google` verifies the Google ID Token directly against `https://oauth2.googleapis.com/tokeninfo`, strictly validating `aud == GOOGLE_CLIENT_ID` and `email_verified == true`.
   * First-time Gmail users automatically receive an isolated SaaS **Workspace** + **Admin** owner account (with optional starter Shopee sample data). Returning users sign directly into their existing workspace.
2. **Email & Password Registration (`POST /api/register` & `POST /api/login`):** Create a custom store workspace directly from the **Create Store (Free)** tab.
3. **1-Click Demo Sandbox (`POST /api/demo-login`):** Instantly test any of the 5 RBAC roles without typing credentials.

### Enabling Gmail Sign-In (Free, 3 Steps)
1. Open **Google Cloud Console** → **APIs & Services** → **Credentials** → **Create Credentials** → **OAuth client ID** → **Web application**.
2. Add **Authorized JavaScript origins**:
   * Local: `http://localhost:5173`
   * Production: your Vercel URL (e.g., `https://your-app.vercel.app`)
3. Set `GOOGLE_CLIENT_ID=<your-client-id>.apps.googleusercontent.com` in `fastapi_backend/.env` (local) or Render **Environment Variables** (production). **Never commit real keys to Git.**

---

## Security Hardening

* **Rate Limiting Middleware:** Sliding-window per-IP rate limiting across `auth` (`20 req/min`, including `/api/login`, `/api/register`, `/api/auth/google`), `ai` (`30 req/min`), and `api` (`180 req/min`) buckets.
* **OWASP Security Headers:** `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, `Referrer-Policy`, `Permissions-Policy`, and `Strict-Transport-Security` (in production).
* **Production Guardrails:** Interactive Swagger/ReDoc docs are automatically disabled when `ENVIRONMENT=production`; unhandled exceptions return sanitized `500` responses without leaking stack traces; `SECRET_KEY` is enforced in production.
* **Zero-Secret Repository:** All sensitive keys (`SECRET_KEY`, `DATABASE_URL`, `GOOGLE_CLIENT_ID`, `GEMINI_API_KEY`) are managed strictly via environment variables (`.env` is gitignored; `render.yaml` uses `sync: false`).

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
.\.venv\Scripts\python.exe test_google_auth.py
.\.venv\Scripts\python.exe test_security.py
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

## Zero-Secret Cloud Deployment

* **Database:** Create a free **TiDB Cloud Serverless** MySQL-compatible cluster and copy the TLS `DATABASE_URL`.
* **Backend (Render):** Connect this repository using [render.yaml](render.yaml). Configure `DATABASE_URL`, `ALLOWED_ORIGINS`, and optional `GOOGLE_CLIENT_ID` / `GEMINI_API_KEY` directly in the Render Dashboard (`SECRET_KEY` is auto-generated).
* **Frontend (Vercel):** Deploy the `project/` root directory using [vercel.json](vercel.json) and set `VITE_API_URL` to your Render backend URL.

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
- **BR05 — Multi-Tenant Isolation:** Every business record is strictly scoped by `workspace_id` derived from the authenticated JWT.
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
