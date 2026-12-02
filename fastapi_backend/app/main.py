from contextlib import asynccontextmanager
from fastapi import FastAPI, Request, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from fastapi.exceptions import RequestValidationError
from app.config import settings
from app.database import ensure_schema_upgrades
from app.security import RateLimitMiddleware, SecurityHeadersMiddleware
from app.routers import (
    auth, dashboard, analytics, products, inventory,
    orders, customers, promotions, recommendations,
    forecast, activity_logs, users, settings as settings_router,
    notifications, imports, copilot
)

ensure_schema_upgrades()

@asynccontextmanager
async def lifespan(app: FastAPI):
    ensure_schema_upgrades()
    yield

app = FastAPI(
    title="SRMS API (FastAPI)",
    description="Smart Revenue Management System Backend built with FastAPI and Python",
    version="3.0.0",
    # Disable public Swagger/OpenAPI docs in production to prevent API reconnaissance
    docs_url=None if settings.IS_PRODUCTION else "/docs",
    redoc_url=None if settings.IS_PRODUCTION else "/redoc",
    openapi_url=None if settings.IS_PRODUCTION else "/openapi.json",
    lifespan=lifespan,
)

# Security Middlewares (OWASP headers + Sliding-window Rate Limiter)
app.add_middleware(SecurityHeadersMiddleware)
app.add_middleware(RateLimitMiddleware)

# Strict CORS origins (never wildcard '*' with credentials)
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.ALLOWED_ORIGINS,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "DELETE", "OPTIONS"],
    allow_headers=["Authorization", "Content-Type", "Accept"],
)

@app.exception_handler(RequestValidationError)
async def validation_exception_handler(request: Request, exc: RequestValidationError):
    errors = exc.errors()
    first_msg = errors[0].get("msg", "Validation error") if errors else "Validation error"
    return JSONResponse(
        status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
        content={"message": first_msg, "detail": first_msg, "errors": errors}
    )

app.include_router(auth.router)
app.include_router(users.router)
app.include_router(settings_router.router)
app.include_router(notifications.router)
app.include_router(dashboard.router)
app.include_router(analytics.router)
app.include_router(products.router)
app.include_router(inventory.router)
app.include_router(orders.router)
app.include_router(customers.router)
app.include_router(promotions.router)
app.include_router(recommendations.router)
app.include_router(forecast.router)
app.include_router(copilot.router)
app.include_router(activity_logs.router)
app.include_router(imports.router)

@app.get("/")
def root():
    return {
        "system": "SRMS - Smart Revenue Management System",
        "version": "3.0.0",
        "status": "Online"
    }
