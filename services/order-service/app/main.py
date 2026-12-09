# py -m uvicorn app.main:app --reload --app-dir services/order-service --port 8003

import os
import httpx

from uuid import UUID
from fastapi import FastAPI, HTTPException, status, Depends
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session
from enum import Enum

from app.database import engine, Base, SessionLocal
from app import models

PRODUCT_SERVICE_URL = os.getenv(
    "PRODUCT_SERVICE_URL",
    "http://127.0.0.1:8001"
)

INVENTORY_SERVICE_URL = os.getenv(
    "INVENTORY_SERVICE_URL",
    "http://127.0.0.1:8002"
)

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
    product_id: UUID
    quantity: int = Field(gt=0)

class OrderStatus(str, Enum):
    pending = "pending"
    confirmed = "confirmed"

class OrderUpdate(BaseModel):
    quantity: int = Field(gt=0)

@app.post("/orders", status_code=status.HTTP_201_CREATED)
def create_order(
    order: OrderCreate,
    db: Session = Depends(get_db)
):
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

    try:
        product_data = response.json()
        product_price = product_data["product"]["price"]
        total_price = product_price * order.quantity
    except (ValueError, KeyError, TypeError):
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="Invalid response from Product Service"
        )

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

    try:
        available_stock = inventory_response.json()["inventory"]["stock"]
    except (ValueError, KeyError, TypeError):
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="Invalid response from Inventory Service"
        )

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

    db_order = models.Order(
        product_id=str(order.product_id),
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
                    status_code=status.HTTP_502_BAD_GATEWAY,
                    detail="Order creation failed and stock restoration failed"
                )
        except httpx.RequestError:
            raise HTTPException(
                status_code=status.HTTP_502_BAD_GATEWAY,
                detail="Order creation failed and stock restoration could not be completed"
            )
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Order creation failed. Stock has been restored."
        )

    return {
        "id": db_order.id,
        "message": "Order created successfully",
        "order": {
            "product_id": db_order.product_id,
            "quantity": db_order.quantity,
            "total_price": db_order.total_price,
            "status": db_order.status
        }
    }

@app.get("/orders")
def get_all_orders(
    db: Session = Depends(get_db)
):
    try:
        db_orders = db.query(models.Order).all()
    except Exception:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to retrieve orders"
        )

    return {
        "orders": [
            {
                "id": order.id,
                "product_id": order.product_id,
                "quantity": order.quantity,
                "total_price": order.total_price,
                "status": order.status
            }
            for order in db_orders
        ]
    }

@app.get("/orders/{order_id}")
def get_order(
    order_id: UUID,
    db: Session = Depends(get_db)
):
    try:
        db_order = db.query(models.Order).filter(
            models.Order.id == str(order_id)
        ).first()
    except Exception:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to retrieve order"
        )

    if not db_order:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Order not found"
        )

    return {
        "id": db_order.id,
        "order": {
            "product_id": db_order.product_id,
            "quantity": db_order.quantity,
            "total_price": db_order.total_price,
            "status": db_order.status
        }
    }

@app.put("/orders/{order_id}")
def update_order(
    order_id: UUID,
    order: OrderUpdate,
    db: Session = Depends(get_db)
):
    try:
        db_order = db.query(models.Order).filter(
            models.Order.id == str(order_id)
        ).first()
    except Exception:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to retrieve order"
        )

    if not db_order:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Order not found"
        )

    if db_order.status == "confirmed":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Confirmed orders cannot be updated"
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

    try:
        product_price = response.json()["product"]["price"]
    except (ValueError, KeyError, TypeError):
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="Invalid response from Product Service"
        )

    quantity_difference = order.quantity - db_order.quantity

    if quantity_difference > 0:
        try:
            inventory_response = httpx.put(
                f"{INVENTORY_SERVICE_URL}/inventory/{db_order.product_id}/deduct",
                params={"quantity": quantity_difference},
                timeout=5.0
            )
        except httpx.RequestError:
            raise HTTPException(
                status_code=status.HTTP_502_BAD_GATEWAY,
                detail="Unable to connect to Inventory Service"
            )

        if inventory_response.status_code != 200:
            if inventory_response.status_code == 400:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail=inventory_response.json().get(
                        "detail", "Insufficient stock"
                    )
                )

            raise HTTPException(
                status_code=status.HTTP_502_BAD_GATEWAY,
                detail="Failed to deduct inventory"
            )

    elif quantity_difference < 0:
        try:
            inventory_response = httpx.put(
                f"{INVENTORY_SERVICE_URL}/inventory/{db_order.product_id}/restore",
                params={"quantity": abs(quantity_difference)},
                timeout=5.0
            )
        except httpx.RequestError:
            raise HTTPException(
                status_code=status.HTTP_502_BAD_GATEWAY,
                detail="Unable to connect to Inventory Service"
            )

        if inventory_response.status_code != 200:
            raise HTTPException(
                status_code=status.HTTP_502_BAD_GATEWAY,
                detail="Failed to restore inventory"
            )

    try:
        db_order.quantity = order.quantity
        db_order.total_price = product_price * order.quantity

        db.commit()
        db.refresh(db_order)
    except Exception:
        db.rollback()

        if quantity_difference > 0:
            compensation_url = (
                f"{INVENTORY_SERVICE_URL}/inventory/"
                f"{db_order.product_id}/restore"
            )
            compensation_quantity = quantity_difference

        elif quantity_difference < 0:
            compensation_url = (
                f"{INVENTORY_SERVICE_URL}/inventory/"
                f"{db_order.product_id}/deduct"
            )
            compensation_quantity = abs(quantity_difference)

        else:
            compensation_url = None

        if compensation_url:
            try:
                compensation_response = httpx.put(
                    compensation_url,
                    params={"quantity": compensation_quantity},
                    timeout=5.0
                )

                if compensation_response.status_code != 200:
                    raise HTTPException(
                        status_code=status.HTTP_502_BAD_GATEWAY,
                        detail="Order update failed and inventory compensation failed"
                    )
            except httpx.RequestError:
                raise HTTPException(
                    status_code=status.HTTP_502_BAD_GATEWAY,
                    detail="Order update failed and inventory compensation could not be completed"
                )
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Order update failed. Inventory has been restored."
        )

    return {
        "id": db_order.id,
        "message": "Order updated successfully",
        "order": {
            "product_id": db_order.product_id,
            "quantity": db_order.quantity,
            "total_price": db_order.total_price,
            "status": db_order.status
        }
    }

@app.delete("/orders/{order_id}")
def delete_order(
    order_id: UUID,
    db: Session = Depends(get_db)
):
    try:
        db_order = db.query(models.Order).filter(
            models.Order.id == str(order_id)
        ).first()
    except Exception:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to retrieve order"
        )

    if not db_order:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Order not found"
        )

    if db_order.status == "confirmed":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Confirmed orders cannot be deleted"
        )

    try:
        inventory_response = httpx.put(
            f"{INVENTORY_SERVICE_URL}/inventory/{db_order.product_id}/restore",
            params={"quantity": db_order.quantity},
            timeout=5.0
        )
    except httpx.RequestError:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="Unable to connect to Inventory Service"
        )

    if inventory_response.status_code != 200:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="Failed to restore inventory"
        )

    try:
        db.delete(db_order)
        db.commit()
    except Exception:
        db.rollback()
        try:
            compensation_response = httpx.put(
                f"{INVENTORY_SERVICE_URL}/inventory/{db_order.product_id}/deduct",
                params={"quantity": db_order.quantity},
                timeout=5.0
            )

            if compensation_response.status_code != 200:
                raise HTTPException(
                    status_code=status.HTTP_502_BAD_GATEWAY,
                    detail="Order deletion failed and inventory compensation failed"
                )
        except httpx.RequestError:
            raise HTTPException(
                status_code=status.HTTP_502_BAD_GATEWAY,
                detail="Order deletion failed and inventory compensation could not be completed"
            )
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Order deletion failed. Inventory has been restored to its previous state."
        )

    return {
        "id": db_order.id,
        "message": "Order deleted successfully",
        "order": {
            "product_id": db_order.product_id
        }
    }

@app.put("/orders/{order_id}/confirm")
def confirm_order(
    order_id: UUID,
    db: Session = Depends(get_db)
):
    try:
        db_order = db.query(models.Order).filter(
            models.Order.id == str(order_id)
        ).first()
    except Exception:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to retrieve order"
        )

    if not db_order:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Order not found"
        )

    if db_order.status != "pending":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Only pending orders can be confirmed"
        )

    try:
        db_order.status = "confirmed"
        db.commit()
        db.refresh(db_order)
    except Exception:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to confirm order"
        )

    return {
        "id": db_order.id,
        "message": "Order confirmed successfully",
        "order": {
            "product_id": db_order.product_id,
            "quantity": db_order.quantity,
            "total_price": db_order.total_price,
            "status": db_order.status
        }
    }

@app.get("/")
def home():
    return {
        "message": "Order Service is running!"
    }