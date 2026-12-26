from typing import Optional, List, Any, Literal
from datetime import datetime
from pydantic import BaseModel, Field

# Auth Schemas
class LoginRequest(BaseModel):
    email: str
    password: str

class UserProfileResponse(BaseModel):
    id: int
    name: str
    email: str
    role: str
    status: str

    class Config:
        from_attributes = True

class LoginResponse(BaseModel):
    user: UserProfileResponse
    token: str

class UpdateProfileRequest(BaseModel):
    name: str
    email: Optional[str] = None
    avatar_url: Optional[str] = None

class UpdatePasswordRequest(BaseModel):
    current_password: str
    new_password: str
    new_password_confirmation: str

# Customer Schemas
class CustomerCreateRequest(BaseModel):
    name: str
    email: Optional[str] = None
    phone: Optional[str] = None
    address: Optional[str] = None

class CustomerUpdateRequest(BaseModel):
    name: Optional[str] = None
    email: Optional[str] = None
    phone: Optional[str] = None
    address: Optional[str] = None

# Order Schemas
class OrderItemCreate(BaseModel):
    product_id: int = Field(..., ge=1)
    quantity: int = Field(..., ge=1, le=10000)
    promotion_id: Optional[int] = None

class OrderCreateRequest(BaseModel):
    customer_id: int = Field(..., ge=1)
    payment_method: str = "Cash"
    items: List[OrderItemCreate] = Field(..., min_length=1, max_length=100)

OrderStatus = Literal["Pending", "Processing", "Completed", "Cancelled", "Refunded"]

class OrderUpdateRequest(BaseModel):
    status: OrderStatus

# Inventory Adjustment Schema
class InventoryAdjustRequest(BaseModel):
    type: str  # IN, OUT, ADJUSTMENT
    quantity: int = Field(..., ge=0, le=1000000)
    note: Optional[str] = None

# Recommendation Actions
class RecommendationActionRequest(BaseModel):
    notes: Optional[str] = None

# Promotion Schemas
class PromotionCreateRequest(BaseModel):
    name: str
    discount_type: str
    discount_value: float
    start_date: str
    end_date: str
    min_order_value: Optional[float] = 0
    product_ids: Optional[List[int]] = []

class PromotionUpdateRequest(BaseModel):
    name: Optional[str] = None
    discount_type: Optional[str] = None
    discount_value: Optional[float] = None
    start_date: Optional[str] = None
    end_date: Optional[str] = None
    min_order_value: Optional[float] = None
    status: Optional[str] = None
    product_ids: Optional[List[int]] = None
