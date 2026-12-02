from typing import List, Union
from fastapi import Depends, HTTPException, status
from app.models import User
from app.auth import get_current_user

class PermissionService:
    ROLE_ADMIN = "admin"
    ROLE_DIRECTOR = "director"
    ROLE_MANAGER = "manager"
    ROLE_STAFF = "staff"
    ROLE_CUSTOMER_SERVICE = "customer_service"

    MATRIX = {
        # 1. Dashboard
        "dashboard.view": ["admin", "director", "manager"],

        # 2. Revenue Analytics
        "revenue_analytics.view": ["admin", "director", "manager"],

        # 3. Product Analytics
        "product_analytics.view": ["admin", "director", "manager"],

        # 4. Customer Analytics (RFM)
        "customer_analytics.view": ["admin", "director", "manager", "customer_service"],

        # 5. Customer Detail / CRUD
        "customer.view": ["admin", "director", "manager", "customer_service"],
        "customer.create": ["admin", "staff"],
        "customer.update": ["admin", "customer_service"],

        # 6. Forecast & AI Insights
        "forecast.view": ["admin", "director", "manager"],
        "insights.view": ["admin", "director", "manager"],

        # 7. AI Recommendations
        "recommendations.view": ["admin", "director", "manager"],
        "recommendations.action": ["admin", "manager"],

        # 8. Products (Catalog)
        "products.view": ["admin", "director", "manager", "staff"],
        "products.manage": ["admin"],

        # 9. Inventory
        "inventory.view": ["admin", "director", "manager", "staff"],
        "inventory.adjust": ["admin", "manager"],

        # 10. Orders
        "orders.view": ["admin", "director", "manager", "staff"],
        "orders.create": ["admin", "staff"],
        "orders.import": ["admin", "manager"],
        "orders.update_progress": ["admin", "staff"],
        "orders.cancel_refund": ["admin", "manager"],

        # 11. Promotions
        "promotions.view": ["admin", "director", "manager", "staff"],
        "promotions.manage": ["admin", "manager"],

        # 12. Activity Log
        "activity_logs.view": ["admin", "director"],

        # 13. System & Users
        "system.manage": ["admin"],
    }

    @staticmethod
    def get_role_name(user: User) -> str:
        if not user or not user.role:
            return ""
        return user.role.name.lower()

    @classmethod
    def can(cls, user: User, permission: str) -> bool:
        user_role = cls.get_role_name(user)
        if not user_role or permission not in cls.MATRIX:
            return False
        return user_role in cls.MATRIX[permission]

def require_permission(permission: str):
    def dependency(user: User = Depends(get_current_user)) -> User:
        if not PermissionService.can(user, permission):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Forbidden. You do not have permission to perform this action [{permission}]."
            )
        return user
    return dependency
