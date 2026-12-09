# py -m uvicorn app.main:app --reload --app-dir services/inventory-service --port 8002

import os
import httpx

from uuid import UUID
from fastapi import FastAPI, HTTPException, status, Depends, Query
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session
from sqlalchemy import update
from sqlalchemy.exc import IntegrityError

from app.database import engine, Base, SessionLocal
from app import models

PRODUCT_SERVICE_URL = os.getenv(
    "PRODUCT_SERVICE_URL",
    "http://127.0.0.1:8001"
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

class InventoryCreate(BaseModel):
    product_id: UUID
    stock: int = Field(ge=0)

class InventoryUpdate(BaseModel):
    stock: int = Field(ge=0)

@app.post("/inventory", status_code=status.HTTP_201_CREATED)
def create_inventory(
    inventory: InventoryCreate,
    db: Session = Depends(get_db)
):
    try:
        response = httpx.get(
            f"{PRODUCT_SERVICE_URL}/products/{inventory.product_id}",
            timeout=5.0
        )
    except httpx.RequestError:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="Product Service is unavailable"
        )

    if response.status_code == 404:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Product not found"
        )

    if response.status_code != 200:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="Could not verify product"
        )

    try:
        existing_inventory = db.query(models.Inventory).filter(
            models.Inventory.product_id == str(inventory.product_id)
        ).first()
    except Exception:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to retrieve inventory"
        )

    if existing_inventory:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Inventory already exists for this product"
        )

    db_inventory = models.Inventory(
        product_id=str(inventory.product_id),
        stock=inventory.stock
    )

    try:
        db.add(db_inventory)
        db.commit()
        db.refresh(db_inventory)
    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Inventory already exists for this product"
        )
    except Exception:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to create inventory"
        )

    return {
        "id": db_inventory.id,
        "message": "Inventory created successfully",
        "inventory": {
            "product_id": db_inventory.product_id,
            "stock": db_inventory.stock
        }
    }

@app.get("/inventory")
def get_all_inventory(
    db: Session = Depends(get_db)
):
    try:
        db_inventory_items = db.query(models.Inventory).all()
    except Exception:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to retrieve inventory"
        )

    return {
        "inventory": [
            {
                "id": item.id,
                "product_id": item.product_id,
                "stock": item.stock
            }
            for item in db_inventory_items
        ]
    }

@app.get("/inventory/{product_id}")
def get_inventory(
    product_id: UUID,
    db: Session = Depends(get_db)
):
    try:
        db_inventory = db.query(models.Inventory).filter(
            models.Inventory.product_id == str(product_id)
        ).first()
    except Exception:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to retrieve inventory"
        )

    if not db_inventory:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Inventory not found"
        )

    return {
        "id": db_inventory.id,
        "inventory": {
            "product_id": db_inventory.product_id,
            "stock": db_inventory.stock
        }
    }

@app.put("/inventory/{product_id}")
def update_inventory(
    product_id: UUID,
    inventory: InventoryUpdate,
    db: Session = Depends(get_db)
):
    try:
        db_inventory = db.query(models.Inventory).filter(
            models.Inventory.product_id == str(product_id)
        ).first()
    except Exception:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to retrieve inventory"
        )

    if not db_inventory:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Inventory not found"
        )

    db_inventory.stock = inventory.stock

    try:
        db.commit()
        db.refresh(db_inventory)
    except Exception:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to update inventory"
        )

    return {
        "id": db_inventory.id,
        "message": "Inventory updated successfully",
        "inventory": {
            "product_id": db_inventory.product_id,
            "stock": db_inventory.stock
        }
    }

@app.delete("/inventory/{product_id}")
def delete_inventory(
    product_id: UUID,
    db: Session = Depends(get_db)
):
    try:
        db_inventory = db.query(models.Inventory).filter(
            models.Inventory.product_id == str(product_id)
        ).first()
    except Exception:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to retrieve inventory"
        )

    if not db_inventory:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Inventory not found"
        )

    try:
        db.delete(db_inventory)
        db.commit()
    except Exception:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to delete inventory"
        )

    return {
        "id": db_inventory.id,
        "message": "Inventory deleted successfully",
        "inventory": {
            "product_id": db_inventory.product_id
        }
    }

@app.put("/inventory/{product_id}/deduct")
def deduct_stock(
    product_id: UUID,
    quantity: int = Query(gt=0),
    db: Session = Depends(get_db)
):
    try:
        result = db.execute(
            update(models.Inventory)
            .where(
                models.Inventory.product_id == str(product_id),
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
        try:
            db_inventory = db.query(models.Inventory).filter(
                models.Inventory.product_id == str(product_id)
            ).first()
        except Exception:
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail="Failed to retrieve inventory"
            )

        if not db_inventory:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Inventory not found"
            )

        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Insufficient stock"
        )

    try:
        db_inventory = db.query(models.Inventory).filter(
            models.Inventory.product_id == str(product_id)
        ).first()
    except Exception:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to retrieve inventory"
        )

    if not db_inventory:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Inventory not found"
        )

    return {
        "id": db_inventory.id,
        "message": "Stock deducted successfully",
        "inventory": {
            "product_id": db_inventory.product_id,
            "stock": db_inventory.stock
        }
    }

@app.put("/inventory/{product_id}/restore")
def restore_stock(
    product_id: UUID,
    quantity: int = Query(gt=0),
    db: Session = Depends(get_db)
):
    try:
        db_inventory = db.query(models.Inventory).filter(
            models.Inventory.product_id == str(product_id)
        ).first()
    except Exception:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to retrieve inventory"
        )

    if not db_inventory:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Inventory not found"
        )

    try:
        db_inventory.stock += quantity
        db.commit()
        db.refresh(db_inventory)
    except Exception:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to restore stock"
        )

    return {
        "id": db_inventory.id,
        "message": "Stock restored successfully",
        "inventory": {
            "product_id": db_inventory.product_id,
            "stock": db_inventory.stock
        }
    }

@app.get("/")
def home():
    return {
        "message": "Inventory Service is running!"
    }