from fastapi import FastAPI, Request, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from fastapi.exceptions import RequestValidationError
from app.routers import (
    auth, dashboard, analytics, products, inventory,
    orders, customers, promotions, recommendations,
    forecast, activity_logs
)

app = FastAPI(
    title="SRMS API (FastAPI)",
    description="Smart Revenue Management System Backend built with FastAPI and Python",
    version="1.0.0",
    docs_url="/docs",
    redoc_url="/redoc"
)

# CORS configuration
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Custom validation exception handler to return 422 JSON matching frontend expectations
@app.exception_handler(RequestValidationError)
async def validation_exception_handler(request: Request, exc: RequestValidationError):
    errors = exc.errors()
    first_msg = errors[0].get("msg", "Validation error") if errors else "Validation error"
    return JSONResponse(
        status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
        content={"message": first_msg, "errors": errors}
    )

# Register routers
app.include_router(auth.router)
app.include_router(dashboard.router)
app.include_router(analytics.router)
app.include_router(products.router)
app.include_router(inventory.router)
app.include_router(orders.router)
app.include_router(customers.router)
app.include_router(promotions.router)
app.include_router(recommendations.router)
app.include_router(forecast.router)
app.include_router(activity_logs.router)

@app.get("/")
def root():
    return {
        "system": "SRMS - Smart Revenue Management System",
        "engine": "FastAPI (Python 3.14)",
        "docs": "/docs",
        "status": "Online"
    }
