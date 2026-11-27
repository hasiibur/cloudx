# py -m uvicorn app.main:app --reload --app-dir services/order-service --port 8001

import httpx
from fastapi import FastAPI, HTTPException, status, Depends
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.database import engine, Base, SessionLocal
from app import models

PRODUCT_SERVICE_URL = "http://127.0.0.1:8000"
INVENTORY_SERVICE_URL = "http://127.0.0.1:8002"

app = FastAPI(
    title="Order Service",
    description="API for managing customer orders",
    version="1.0.0"
)

Base.metadata.create_all(bind=engine)

def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()

class OrderCreate(BaseModel):
    product_id: str
    quantity: int = Field(gt=0)

class OrderUpdate(BaseModel):
    quantity: int = Field(gt=0)
    status: str

@app.post("/orders", status_code=status.HTTP_201_CREATED)
def create_order(order: OrderCreate, db: Session = Depends(get_db)):
    try:
        response = httpx.get(
            f"{PRODUCT_SERVICE_URL}/products/{order.product_id}",
            timeout=5.0
        )
    except httpx.RequestError:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="Unable to connect to Product Service"
        )

    if response.status_code == 404:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Product not found"
        )

    if response.status_code != 200:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="Product Service unavailable"
        )

    product_data = response.json()
    product_price = product_data["product"]["price"]

    try:
        inventory_response = httpx.get(
            f"{INVENTORY_SERVICE_URL}/inventory/{order.product_id}",
            timeout=5.0
        )
    except httpx.RequestError:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="Unable to connect to Inventory Service"
        )

    if inventory_response.status_code == 404:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Inventory not found"
        )

    if inventory_response.status_code != 200:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="Inventory Service unavailable"
        )

    available_stock = inventory_response.json()["stock"]

    if available_stock < order.quantity:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Insufficient stock"
        )

    try:
        deduct_response = httpx.put(
            f"{INVENTORY_SERVICE_URL}/inventory/{order.product_id}/deduct",
            params={"quantity": order.quantity},
            timeout=5.0
        )
    except httpx.RequestError:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="Unable to connect to Inventory Service"
        )

    if deduct_response.status_code == 400:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=deduct_response.json().get(
                "detail", "Insufficient stock"
            )
        )

    if deduct_response.status_code != 200:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="Failed to deduct inventory stock"
        )

    total_price = product_price * order.quantity

    db_order = models.Order(
        product_id=order.product_id,
        quantity=order.quantity,
        total_price=total_price
    )

    try:
        db.add(db_order)
        db.commit()
        db.refresh(db_order)

    except Exception:
        db.rollback()

        try:
            restore_response = httpx.put(
                f"{INVENTORY_SERVICE_URL}/inventory/{order.product_id}/restore",
                params={"quantity": order.quantity},
                timeout=5.0
            )

            if restore_response.status_code != 200:
                raise HTTPException(
                    status_code=502,
                    detail="Order creation failed and stock restoration failed"
                )

        except httpx.RequestError:
            raise HTTPException(
                status_code=502,
                detail="Order creation failed and stock restoration could not be completed"
            )

        raise HTTPException(
            status_code=500,
            detail="Order creation failed. Stock has been restored."
        )

    return {
        "message": "Order created successfully",
        "order": {
            "id": db_order.id,
            "product_id": db_order.product_id,
            "quantity": db_order.quantity,
            "total_price": db_order.total_price,
            "status": db_order.status
        }
    }

@app.get("/orders")
def get_all_orders(db: Session = Depends(get_db)):
    orders = db.query(models.Order).all()

    return {
        "orders": [
            {
                "id": order.id,
                "product_id": order.product_id,
                "quantity": order.quantity,
                "total_price": order.total_price,
                "status": order.status
            }
            for order in orders
        ]
    }

@app.get("/orders/{order_id}")
def get_order(order_id: str, db: Session = Depends(get_db)):
    order = db.query(models.Order).filter(
        models.Order.id == order_id
    ).first()

    if not order:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Order not found"
        )

    return {
        "id": order.id,
        "product_id": order.product_id,
        "quantity": order.quantity,
        "total_price": order.total_price,
        "status": order.status
    }

@app.put("/orders/{order_id}")
def update_order(
    order_id: str,
    order: OrderUpdate,
    db: Session = Depends(get_db)
):
    db_order = db.query(models.Order).filter(
        models.Order.id == order_id
    ).first()

    if not db_order:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Order not found"
        )

    try:
        response = httpx.get(
            f"{PRODUCT_SERVICE_URL}/products/{db_order.product_id}",
            timeout=5.0
        )
    except httpx.RequestError:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="Unable to connect to Product Service"
        )

    if response.status_code == 404:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Product not found"
        )

    if response.status_code != 200:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="Product Service unavailable"
        )

    product_price = response.json()["product"]["price"]

    db_order.quantity = order.quantity
    db_order.total_price = product_price * order.quantity
    db_order.status = order.status

    db.commit()
    db.refresh(db_order)

    return {
        "message": "Order updated successfully",
        "id": db_order.id
    }

@app.delete("/orders/{order_id}")
def delete_order(
    order_id: str,
    db: Session = Depends(get_db)
):
    db_order = db.query(models.Order).filter(
        models.Order.id == order_id
    ).first()

    if not db_order:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Order not found"
        )

    db.delete(db_order)
    db.commit()

    return {
        "message": "Order deleted successfully",
        "id": order_id
    }

@app.get("/")
def home():
    return {"message": "Order Service is running!"}