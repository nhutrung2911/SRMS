from datetime import datetime
from typing import Optional, List
from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session
from sqlalchemy import desc
from app.database import get_db
from app.models import Product, Category, Brand, Supplier, ProductImage, PriceHistory, InventoryTransaction, User
from app.permissions import require_permission

router = APIRouter(prefix="/api", tags=["Products"])

@router.get("/products")
def list_products(
    current_user: User = Depends(require_permission("products.view")),
    db: Session = Depends(get_db)
):
    products = db.query(
        Product.id, Product.name, Product.sku,
        Product.cost_price, Product.base_price, Product.current_price,
        Product.stock_quantity, Product.reorder_level, Product.status,
        Category.name.label("category_name"),
        Brand.name.label("brand_name")
    ).outerjoin(Category, Product.category_id == Category.id)\
     .outerjoin(Brand, Product.brand_id == Brand.id)\
     .order_by(desc(Product.id)).all()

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
        for p in products
    ]

@router.get("/products/{product_id}")
def get_product(
    product_id: int,
    current_user: User = Depends(require_permission("products.view")),
    db: Session = Depends(get_db)
):
    p = db.query(Product).filter(Product.id == product_id).first()
    if not p:
        raise HTTPException(status_code=404, detail="Product not found")

    images = [{"id": img.id, "image_url": img.image_url, "is_primary": img.is_primary} for img in p.images]

    return {
        "id": p.id,
        "name": p.name,
        "sku": p.sku,
        "category_id": p.category_id,
        "brand_id": p.brand_id,
        "supplier_id": p.supplier_id,
        "cost_price": float(p.cost_price or 0),
        "base_price": float(p.base_price or 0),
        "current_price": float(p.current_price or 0),
        "stock_quantity": p.stock_quantity,
        "reorder_level": p.reorder_level,
        "status": p.status,
        "category_name": p.category.name if p.category else None,
        "brand_name": p.brand.name if p.brand else None,
        "supplier_name": p.supplier.name if p.supplier else None,
        "images": images
    }

@router.post("/products")
def create_product(
    payload: dict,
    current_user: User = Depends(require_permission("products.manage")),
    db: Session = Depends(get_db)
):
    cost_price = float(payload.get("cost_price", 0))
    current_price = float(payload.get("current_price", 0))
    if current_price < cost_price:
        raise HTTPException(status_code=422, detail="Selling price cannot be lower than cost price.")

    sku = payload.get("sku")
    if db.query(Product).filter(Product.sku == sku).first():
        raise HTTPException(status_code=422, detail="SKU already exists.")

    p = Product(
        category_id=payload.get("category_id"),
        brand_id=payload.get("brand_id"),
        supplier_id=payload.get("supplier_id"),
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
        it = InventoryTransaction(
            product_id=p.id,
            user_id=current_user.id,
            type="IN",
            quantity=p.stock_quantity,
            reference_type="adjustment",
            note="Initial Stock",
            created_at=datetime.utcnow()
        )
        db.add(it)
        db.commit()

    return {"message": "Product created", "id": p.id}

@router.put("/products/{product_id}")
def update_product(
    product_id: int,
    payload: dict,
    current_user: User = Depends(require_permission("products.manage")),
    db: Session = Depends(get_db)
):
    p = db.query(Product).filter(Product.id == product_id).first()
    if not p:
        raise HTTPException(status_code=404, detail="Not found")

    new_cost = float(payload["cost_price"]) if "cost_price" in payload else float(p.cost_price)
    new_price = float(payload["current_price"]) if "current_price" in payload else float(p.current_price)

    if new_price < new_cost:
        raise HTTPException(status_code=422, detail=f"Selling price ({new_price}) cannot be lower than cost price ({new_cost}).")

    old_price = float(p.current_price)
    if "current_price" in payload and new_price != old_price:
        ph = PriceHistory(
            product_id=p.id,
            old_price=old_price,
            new_price=new_price,
            changed_by=current_user.id,
            reason="Price updated via Admin",
            changed_at=datetime.utcnow()
        )
        db.add(ph)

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
    p = db.query(Product).filter(Product.id == product_id).first()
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
    cats = db.query(Category).all()
    return [{"id": c.id, "name": c.name} for c in cats]

@router.get("/brands")
def get_brands(
    current_user: User = Depends(require_permission("products.view")),
    db: Session = Depends(get_db)
):
    brands = db.query(Brand).all()
    return [{"id": b.id, "name": b.name} for b in brands]

@router.get("/suppliers")
def get_suppliers(
    current_user: User = Depends(require_permission("products.view")),
    db: Session = Depends(get_db)
):
    suppliers = db.query(Supplier).all()
    return [{"id": s.id, "name": s.name, "contact_info": s.contact_info} for s in suppliers]
