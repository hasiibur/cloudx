# py -m uvicorn app.main:app --reload --app-dir services/inventory-service --port 8002

from fastapi import FastAPI, HTTPException, Depends, Query
from sqlalchemy.orm import Session

from app.database import engine, Base, SessionLocal
from app import models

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

@app.post("/inventory")
def create_inventory(
    product_id: str,
    stock: int = Query(ge=0),
    db: Session = Depends(get_db)
):
    db_inventory = models.Inventory(
        product_id=product_id,
        stock=stock
    )

    db.add(db_inventory)
    db.commit()
    db.refresh(db_inventory)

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

    db.commit()
    db.refresh(inventory)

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

    db.delete(inventory)
    db.commit()

    return {
        "message": "Inventory deleted successfully",
        "product_id": product_id
    }

@app.get("/")
def home():
    return {"message": "Inventory Service is running!"}