# py -m uvicorn app.main:app --reload --app-dir services/inventory-service --port 8002

import os
import httpx
from fastapi import FastAPI, HTTPException, status, Depends, Query
from sqlalchemy.orm import Session
from sqlalchemy import update

from app.database import engine, Base, SessionLocal
from app import models

PRODUCT_SERVICE_URL = os.getenv(
    "PRODUCT_SERVICE_URL",
    "http://127.0.0.1:8000"
)

app = FastAPI(
    title="Inventory Service",
    description="API for managing product inventory",
    version="1.0.0"
)

Base.metadata.create_all(bind=engine)

def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()

@app.post("/inventory", status_code=status.HTTP_201_CREATED)
def create_inventory(
    product_id: str,
    stock: int = Query(ge=0),
    db: Session = Depends(get_db)
):
    try:
        response = httpx.get(
            f"{PRODUCT_SERVICE_URL}/products/{product_id}",
            timeout=5.0
        )
    except httpx.RequestError:
        raise HTTPException(
            status_code=502,
            detail="Product Service is unavailable"
        )

    if response.status_code == 404:
        raise HTTPException(
            status_code=404,
            detail="Product not found"
        )

    if response.status_code != 200:
        raise HTTPException(
            status_code=502,
            detail="Could not verify product"
        )

    existing_inventory = db.query(models.Inventory).filter(
        models.Inventory.product_id == product_id
    ).first()

    if existing_inventory:
        raise HTTPException(
            status_code=409,
            detail="Inventory already exists for this product"
        )

    db_inventory = models.Inventory(
        product_id=product_id,
        stock=stock
    )

    try:
        db.add(db_inventory)
        db.commit()
        db.refresh(db_inventory)

    except Exception:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to create inventory"
        )

    return {
        "message": "Inventory created successfully",
        "inventory": {
            "id": db_inventory.id,
            "product_id": db_inventory.product_id,
            "stock": db_inventory.stock
        }
    }

@app.get("/inventory")
def get_all_inventory(db: Session = Depends(get_db)):
    inventory_items = db.query(models.Inventory).all()

    return {
        "inventory": [
            {
                "id": item.id,
                "product_id": item.product_id,
                "stock": item.stock
            }
            for item in inventory_items
        ]
    }

@app.get("/inventory/{product_id}")
def get_inventory(
    product_id: str,
    db: Session = Depends(get_db)
):
    inventory = db.query(models.Inventory).filter(
        models.Inventory.product_id == product_id
    ).first()

    if not inventory:
        raise HTTPException(
            status_code=404,
            detail="Inventory not found"
        )

    return {
        "id": inventory.id,
        "product_id": inventory.product_id,
        "stock": inventory.stock
    }

@app.put("/inventory/{product_id}")
def update_inventory(
    product_id: str,
    stock: int = Query(ge=0),
    db: Session = Depends(get_db)
):
    inventory = db.query(models.Inventory).filter(
        models.Inventory.product_id == product_id
    ).first()

    if not inventory:
        raise HTTPException(
            status_code=404,
            detail="Inventory not found"
        )

    inventory.stock = stock

    try:
        db.commit()
        db.refresh(inventory)
    except Exception:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to update inventory"
        )

    return {
        "message": "Inventory updated successfully",
        "product_id": inventory.product_id,
        "stock": inventory.stock
    }

@app.delete("/inventory/{product_id}")
def delete_inventory(
    product_id: str,
    db: Session = Depends(get_db)
):
    inventory = db.query(models.Inventory).filter(
        models.Inventory.product_id == product_id
    ).first()

    if not inventory:
        raise HTTPException(
            status_code=404,
            detail="Inventory not found"
        )

    try:
        db.delete(inventory)
        db.commit()
    except Exception:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to delete inventory"
        )

    return {
        "message": "Inventory deleted successfully",
        "product_id": product_id
    }

@app.put("/inventory/{product_id}/deduct")
def deduct_stock(
    product_id: str,
    quantity: int = Query(gt=0),
    db: Session = Depends(get_db)
):
    try:
        result = db.execute(
        update(models.Inventory)
            .where(
                models.Inventory.product_id == product_id,
                models.Inventory.stock >= quantity
            )
            .values(stock=models.Inventory.stock - quantity)
        )
        db.commit()
    except Exception:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to deduct stock"
        )

    if result.rowcount == 0:
        inventory = db.query(models.Inventory).filter(
            models.Inventory.product_id == product_id
        ).first()

        if not inventory:
            raise HTTPException(
                status_code=404,
                detail="Inventory not found"
            )

        raise HTTPException(
            status_code=400,
            detail="Insufficient stock"
        )

    inventory = db.query(models.Inventory).filter(
        models.Inventory.product_id == product_id
    ).first()

    return {
        "message": "Stock deducted successfully",
        "product_id": product_id,
        "remaining_stock": inventory.stock
    }

@app.put("/inventory/{product_id}/restore")
def restore_stock(
    product_id: str,
    quantity: int = Query(gt=0),
    db: Session = Depends(get_db)
):
    inventory = db.query(models.Inventory).filter(
        models.Inventory.product_id == product_id
    ).first()

    if not inventory:
        raise HTTPException(
            status_code=404,
            detail="Inventory not found"
        )

    try:
        inventory.stock += quantity
        db.commit()
        db.refresh(inventory)
    except Exception:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to restore stock"
        )

    return {
        "message": "Stock restored successfully",
        "product_id": product_id,
        "remaining_stock": inventory.stock
    }

@app.get("/")
def home():
    return {"message": "Inventory Service is running!"}