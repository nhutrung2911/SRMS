from datetime import datetime, timedelta
from typing import Optional
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session
from sqlalchemy import desc, or_, func
from app.database import get_db
from app.models import (
    Product, Category, Brand, Supplier, PriceHistory,
    InventoryTransaction, Order, OrderDetail, Recommendation, User
)
from app.permissions import require_permission
from app.tenant import require_workspace_id

router = APIRouter(prefix="/api", tags=["Products"])

@router.get("/products")
def list_products(
    page: Optional[int] = Query(None, ge=1),
    per_page: int = Query(20, ge=1, le=200),
    search: Optional[str] = Query(None),
    category: Optional[str] = Query(None),
    status_filter: Optional[str] = Query(None, alias="status"),
    current_user: User = Depends(require_permission("products.view")),
    db: Session = Depends(get_db)
):
    ws_id = current_user.workspace_id or 1
    query = db.query(
        Product.id, Product.name, Product.sku,
        Product.cost_price, Product.base_price, Product.current_price,
        Product.stock_quantity, Product.reorder_level, Product.status,
        Category.name.label("category_name"),
        Brand.name.label("brand_name")
    ).outerjoin(Category, Product.category_id == Category.id)\
     .outerjoin(Brand, Product.brand_id == Brand.id)\
     .filter(Product.workspace_id == ws_id)

    if search and search.strip():
        like_t = f"%{search.strip()}%"
        query = query.filter(or_(Product.name.ilike(like_t), Product.sku.ilike(like_t)))

    if category and category.lower() != "all":
        query = query.filter(Category.name == category)

    if status_filter and status_filter.lower() != "all":
        query = query.filter(Product.status.ilike(status_filter.strip()))

    query = query.order_by(desc(Product.id))

    def _serialize(rows):
        return [
            {
                "id": p.id,
                "name": p.name,
                "sku": p.sku,
                "cost_price": float(p.cost_price or 0),
                "base_price": float(p.base_price or 0),
                "current_price": float(p.current_price or 0),
                "stock_quantity": p.stock_quantity,
                "reorder_level": p.reorder_level,
                "status": p.status,
                "category_name": p.category_name,
                "brand_name": p.brand_name
            }
            for p in rows
        ]

    # When `page` is omitted (e.g. dropdown selectors in Orders/Promotions modals), return flat list
    if page is None:
        return _serialize(query.all())

    total = query.count()
    paged_rows = query.offset((page - 1) * per_page).limit(per_page).all()
    last_page = max(1, (total + per_page - 1) // per_page)
    return {
        "data": _serialize(paged_rows),
        "current_page": page,
        "per_page": per_page,
        "total": total,
        "last_page": last_page,
    }

@router.get("/products/{product_id}")
def get_product(
    product_id: int,
    current_user: User = Depends(require_permission("products.view")),
    db: Session = Depends(get_db)
):
    ws_id = current_user.workspace_id or 1
    p = db.query(Product).filter(Product.id == product_id, Product.workspace_id == ws_id).first()
    if not p:
        raise HTTPException(status_code=404, detail="Product not found")

    now = datetime.utcnow()
    thirty_days_ago = now - timedelta(days=30)

    # Lifetime sales performance
    lifetime = db.query(
        func.coalesce(func.sum(OrderDetail.quantity), 0),
        func.coalesce(func.sum(OrderDetail.total), 0),
        func.coalesce(func.sum(OrderDetail.profit), 0),
    ).join(Order, OrderDetail.order_id == Order.id)\
     .filter(OrderDetail.product_id == p.id, Order.status == "Completed").first()

    sold_30 = db.query(func.coalesce(func.sum(OrderDetail.quantity), 0))\
        .join(Order, OrderDetail.order_id == Order.id)\
        .filter(
            OrderDetail.product_id == p.id,
            Order.status == "Completed",
            Order.order_date >= thirty_days_ago
        ).scalar() or 0

    velocity = round(float(sold_30) / 30.0, 2)
    days_rem = int(p.stock_quantity / velocity) if velocity > 0 else (0 if p.stock_quantity == 0 else 999)
    risk_level = (
        "critical" if p.stock_quantity == 0
        else "high" if (p.stock_quantity < p.reorder_level or days_rem <= 7)
        else "medium" if days_rem > 90
        else "low"
    )

    # Real 12-week sales trend from completed orders
    twelve_weeks_ago = now - timedelta(weeks=12)
    weekly_rows = db.query(
        Order.order_date,
        OrderDetail.total,
        OrderDetail.profit,
        OrderDetail.quantity,
    ).join(Order, OrderDetail.order_id == Order.id)\
     .filter(
         OrderDetail.product_id == p.id,
         Order.status == "Completed",
         Order.order_date >= twelve_weeks_ago,
     ).all()

    weekly_buckets = []
    for w in range(12):
        w_start = twelve_weeks_ago + timedelta(weeks=w)
        w_end = w_start + timedelta(weeks=1)
        w_rev, w_prof, w_units = 0.0, 0.0, 0
        for r_dt, r_tot, r_prf, r_qty in weekly_rows:
            if r_dt and w_start <= r_dt < w_end:
                w_rev += float(r_tot or 0)
                w_prof += float(r_prf or 0)
                w_units += int(r_qty or 0)
        weekly_buckets.append({
            "label": w_start.strftime("%b %d"),
            "revenue": round(w_rev),
            "profit": round(w_prof),
            "orders": w_units,
        })

    # Related AI Recommendations for this product
    prod_recs = db.query(Recommendation).filter(
        Recommendation.target_type == "product",
        Recommendation.target_id == p.id
    ).order_by(desc(Recommendation.id)).limit(4).all()

    recs_serialized = [
        {
            "id": str(r.id),
            "type": r.type.lower(),
            "title": f"{r.type} Optimization for {p.name}",
            "reason": r.reason,
            "action": r.recommended_action,
            "status": "applied" if r.status == "Applied" else ("dismissed" if r.status == "Rejected" else "pending"),
            "priority": "high" if p.stock_quantity <= p.reorder_level else "medium",
            "confidence": 90,
            "createdDate": r.generated_at.strftime("%Y-%m-%d") if r.generated_at else None,
            "relatedProduct": p.name,
            "impact": "high",
        }
        for r in prod_recs
    ]

    curr_price = float(p.current_price or 0)
    cost_price = float(p.cost_price or 0)
    margin = round(((curr_price - cost_price) / curr_price) * 100, 1) if curr_price > 0 else 0.0

    images = [{"id": img.id, "image_url": img.image_url, "is_primary": img.is_primary} for img in p.images]

    return {
        "id": p.id,
        "name": p.name,
        "sku": p.sku,
        "category_id": p.category_id,
        "brand_id": p.brand_id,
        "supplier_id": p.supplier_id,
        "cost_price": cost_price,
        "base_price": float(p.base_price or 0),
        "current_price": curr_price,
        "stock_quantity": p.stock_quantity,
        "reorder_level": p.reorder_level,
        "status": p.status,
        "category_name": p.category.name if p.category else "Uncategorized",
        "brand_name": p.brand.name if p.brand else "Generic",
        "supplier_name": p.supplier.name if p.supplier else None,
        "images": images,
        "analytics": {
            "units_sold": int(lifetime[0] or 0),
            "revenue": float(lifetime[1] or 0),
            "profit": float(lifetime[2] or 0),
            "margin": margin,
            "sales_velocity": velocity,
            "days_remaining": days_rem,
            "risk_level": risk_level,
            "weekly_trend": weekly_buckets,
            "recommendations": recs_serialized,
        }
    }

@router.post("/products", status_code=201)
def create_product(
    payload: dict,
    current_user: User = Depends(require_permission("products.manage")),
    db: Session = Depends(get_db)
):
    ws_id = require_workspace_id(current_user)
    cost_price = float(payload.get("cost_price", 0))
    current_price = float(payload.get("current_price", 0))
    if current_price < cost_price:
        raise HTTPException(status_code=422, detail="Selling price cannot be lower than cost price.")

    sku = payload.get("sku")
    if db.query(Product).filter(Product.workspace_id == ws_id, Product.sku == sku).first():
        raise HTTPException(status_code=422, detail="SKU already exists.")

    supplier_id = payload.get("supplier_id")
    if supplier_id is not None:
        sup = db.query(Supplier).filter(Supplier.workspace_id == ws_id, Supplier.id == supplier_id).first()
        if not sup:
            raise HTTPException(status_code=404, detail="Supplier not found.")

    category_id = payload.get("category_id")
    if category_id is not None:
        cat = db.query(Category).filter(Category.id == category_id).first()
        if not cat:
            raise HTTPException(status_code=404, detail="Category not found.")

    brand_id = payload.get("brand_id")
    if brand_id is not None:
        br = db.query(Brand).filter(Brand.id == brand_id).first()
        if not br:
            raise HTTPException(status_code=404, detail="Brand not found.")

    p = Product(
        workspace_id=ws_id,
        category_id=payload.get("category_id"),
        brand_id=payload.get("brand_id"),
        supplier_id=supplier_id,
        name=payload.get("name"),
        sku=sku,
        cost_price=cost_price,
        base_price=float(payload.get("base_price", current_price)),
        current_price=current_price,
        stock_quantity=int(payload.get("stock_quantity", 0)),
        reorder_level=int(payload.get("reorder_level", 10)),
        status=payload.get("status", "Active"),
        created_at=datetime.utcnow(),
        updated_at=datetime.utcnow()
    )
    db.add(p)
    db.commit()
    db.refresh(p)

    if p.stock_quantity > 0:
        db.add(InventoryTransaction(
            workspace_id=ws_id,
            product_id=p.id,
            user_id=current_user.id,
            type="IN",
            quantity=p.stock_quantity,
            reference_type="adjustment",
            note="Initial Stock",
            created_at=datetime.utcnow()
        ))
        db.commit()

    return {"message": "Product created", "id": p.id}

@router.put("/products/{product_id}")
def update_product(
    product_id: int,
    payload: dict,
    current_user: User = Depends(require_permission("products.manage")),
    db: Session = Depends(get_db)
):
    ws_id = current_user.workspace_id or 1
    p = db.query(Product).filter(Product.id == product_id, Product.workspace_id == ws_id).first()
    if not p:
        raise HTTPException(status_code=404, detail="Not found")

    new_cost = float(payload["cost_price"]) if "cost_price" in payload else float(p.cost_price)
    new_price = float(payload["current_price"]) if "current_price" in payload else float(p.current_price)

    if new_price < new_cost:
        raise HTTPException(status_code=422, detail=f"Selling price ({new_price}) cannot be lower than cost price ({new_cost}).")

    old_price = float(p.current_price)
    if "current_price" in payload and new_price != old_price:
        db.add(PriceHistory(
            workspace_id=ws_id,
            product_id=p.id,
            old_price=old_price,
            new_price=new_price,
            changed_by=current_user.id,
            reason="Price updated via Admin",
            changed_at=datetime.utcnow()
        ))

    for field in ["category_id", "brand_id", "supplier_id", "name", "sku", "cost_price", "base_price", "current_price", "stock_quantity", "reorder_level", "status"]:
        if field in payload:
            setattr(p, field, payload[field])

    p.updated_at = datetime.utcnow()
    db.commit()
    return {"message": "Product updated"}

@router.delete("/products/{product_id}")
def delete_product(
    product_id: int,
    current_user: User = Depends(require_permission("products.manage")),
    db: Session = Depends(get_db)
):
    ws_id = current_user.workspace_id or 1
    p = db.query(Product).filter(Product.id == product_id, Product.workspace_id == ws_id).first()
    if not p:
        raise HTTPException(status_code=404, detail="Product not found")
    db.delete(p)
    db.commit()
    return {"message": "Product deleted"}

@router.get("/categories")
def get_categories(
    current_user: User = Depends(require_permission("products.view")),
    db: Session = Depends(get_db)
):
    cats = db.query(Category).order_by(Category.id.asc()).all()
    return [
        {"id": c.id, "name": c.name, "workspace_id": c.workspace_id, "is_global": c.workspace_id is None}
        for c in cats
    ]


@router.post("/categories", status_code=201)
def create_category(
    payload: dict,
    current_user: User = Depends(require_permission("products.manage")),
    db: Session = Depends(get_db),
):
    ws_id = require_workspace_id(current_user)
    name = (payload.get("name") or "").strip()
    if not name:
        raise HTTPException(status_code=422, detail="Category name is required.")
    now = datetime.utcnow()
    cat = Category(workspace_id=ws_id, parent_id=payload.get("parent_id"), name=name, created_at=now, updated_at=now)
    db.add(cat)
    db.commit()
    db.refresh(cat)
    return {"id": cat.id, "name": cat.name, "workspace_id": cat.workspace_id, "is_global": False}


@router.put("/categories/{category_id}")
def update_category(
    category_id: int,
    payload: dict,
    current_user: User = Depends(require_permission("products.manage")),
    db: Session = Depends(get_db),
):
    ws_id = require_workspace_id(current_user)
    cat = db.query(Category).filter(Category.id == category_id).first()
    if not cat:
        raise HTTPException(status_code=404, detail="Category not found")
    if cat.workspace_id is None:
        raise HTTPException(status_code=403, detail="Cannot modify a global standard category.")
    if int(cat.workspace_id) != ws_id:
        raise HTTPException(status_code=404, detail="Category not found")
    if "name" in payload and str(payload["name"]).strip():
        cat.name = str(payload["name"]).strip()
    cat.updated_at = datetime.utcnow()
    db.commit()
    return {"id": cat.id, "name": cat.name, "workspace_id": cat.workspace_id, "is_global": False}


@router.delete("/categories/{category_id}")
def delete_category(
    category_id: int,
    current_user: User = Depends(require_permission("products.manage")),
    db: Session = Depends(get_db),
):
    ws_id = require_workspace_id(current_user)
    cat = db.query(Category).filter(Category.id == category_id).first()
    if not cat:
        raise HTTPException(status_code=404, detail="Category not found")
    if cat.workspace_id is None:
        raise HTTPException(status_code=403, detail="Cannot delete a global standard category.")
    if int(cat.workspace_id) != ws_id:
        raise HTTPException(status_code=404, detail="Category not found")
    db.delete(cat)
    db.commit()
    return {"message": "Category deleted"}


@router.get("/brands")
def get_brands(
    current_user: User = Depends(require_permission("products.view")),
    db: Session = Depends(get_db)
):
    brands = db.query(Brand).order_by(Brand.id.asc()).all()
    return [
        {"id": b.id, "name": b.name, "workspace_id": b.workspace_id, "is_global": b.workspace_id is None}
        for b in brands
    ]


@router.post("/brands", status_code=201)
def create_brand(
    payload: dict,
    current_user: User = Depends(require_permission("products.manage")),
    db: Session = Depends(get_db),
):
    ws_id = require_workspace_id(current_user)
    name = (payload.get("name") or "").strip()
    if not name:
        raise HTTPException(status_code=422, detail="Brand name is required.")
    if db.query(Brand).filter(Brand.workspace_id == ws_id, Brand.name == name).first():
        raise HTTPException(status_code=422, detail="Brand already exists in this workspace.")
    now = datetime.utcnow()
    brand = Brand(workspace_id=ws_id, name=name, created_at=now, updated_at=now)
    db.add(brand)
    db.commit()
    db.refresh(brand)
    return {"id": brand.id, "name": brand.name, "workspace_id": brand.workspace_id, "is_global": False}


@router.put("/brands/{brand_id}")
def update_brand(
    brand_id: int,
    payload: dict,
    current_user: User = Depends(require_permission("products.manage")),
    db: Session = Depends(get_db),
):
    ws_id = require_workspace_id(current_user)
    brand = db.query(Brand).filter(Brand.id == brand_id).first()
    if not brand:
        raise HTTPException(status_code=404, detail="Brand not found")
    if brand.workspace_id is None:
        raise HTTPException(status_code=403, detail="Cannot modify a global standard brand.")
    if int(brand.workspace_id) != ws_id:
        raise HTTPException(status_code=404, detail="Brand not found")
    if "name" in payload and str(payload["name"]).strip():
        brand.name = str(payload["name"]).strip()
    brand.updated_at = datetime.utcnow()
    db.commit()
    return {"id": brand.id, "name": brand.name, "workspace_id": brand.workspace_id, "is_global": False}


@router.delete("/brands/{brand_id}")
def delete_brand(
    brand_id: int,
    current_user: User = Depends(require_permission("products.manage")),
    db: Session = Depends(get_db),
):
    ws_id = require_workspace_id(current_user)
    brand = db.query(Brand).filter(Brand.id == brand_id).first()
    if not brand:
        raise HTTPException(status_code=404, detail="Brand not found")
    if brand.workspace_id is None:
        raise HTTPException(status_code=403, detail="Cannot delete a global standard brand.")
    if int(brand.workspace_id) != ws_id:
        raise HTTPException(status_code=404, detail="Brand not found")
    db.delete(brand)
    db.commit()
    return {"message": "Brand deleted"}

@router.get("/suppliers")
def get_suppliers(
    current_user: User = Depends(require_permission("products.view")),
    db: Session = Depends(get_db)
):
    ws_id = require_workspace_id(current_user)
    suppliers = db.query(Supplier).filter(Supplier.workspace_id == ws_id).all()
    return [{"id": s.id, "name": s.name, "contact_info": s.contact_info} for s in suppliers]
