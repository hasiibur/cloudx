# py -m uvicorn app.main:app --reload --app-dir services/payment-service --port 8004

import os
import httpx

from uuid import UUID
from fastapi import FastAPI, HTTPException, status, Depends
from pydantic import BaseModel
from sqlalchemy.orm import Session
from sqlalchemy.exc import IntegrityError
from enum import Enum

from app.database import engine, Base, SessionLocal
from app import models

ORDER_SERVICE_URL = os.getenv(
    "ORDER_SERVICE_URL",
    "http://127.0.0.1:8003"
)

Base.metadata.create_all(bind=engine)

for index in models.Payment.__table__.indexes:
    index.create(bind=engine, checkfirst=True)

app = FastAPI(title="Payment Service")

def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()

class PaymentCreate(BaseModel):
    order_id: UUID
    simulate_success: bool = True

class PaymentStatus(str, Enum):
    pending = "pending"
    successful = "successful"
    failed = "failed"

@app.post("/payments", status_code=status.HTTP_201_CREATED)
def create_payment(
    payment: PaymentCreate,
    db: Session = Depends(get_db)
):
    try:
        response = httpx.get(
            f"{ORDER_SERVICE_URL}/orders/{payment.order_id}",
            timeout=5.0
        )
    except httpx.RequestError:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="Unable to connect to Order Service"
        )

    if response.status_code == 404:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Order not found"
        )

    if response.status_code != 200:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="Order Service unavailable"
        )

    try:
        order_data = response.json()
        order = order_data["order"]

        order_id = order_data["id"]
        amount = float(order["total_price"])
        order_status = order["status"]
    except (ValueError, KeyError, TypeError):
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="Invalid response from Order Service"
        )

    if order_status != "pending":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Only pending orders can be paid"
        )

    try:
        existing_payment = db.query(models.Payment).filter(
            models.Payment.order_id == str(order_id),
            models.Payment.status.in_([
                PaymentStatus.pending.value,
                PaymentStatus.successful.value
            ])
        ).first()
    except Exception:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to check existing payments"
        )

    if existing_payment:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="A payment is already pending or has been completed for this order"
        )

    db_payment = models.Payment(
        order_id=str(order_id),
        amount=amount,
        status=PaymentStatus.pending.value
    )

    try:
        db.add(db_payment)
        db.commit()
        db.refresh(db_payment)
    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="A payment is already pending or has been completed for this order"
        )
    except Exception:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to create payment record"
        )

    if not payment.simulate_success:
        db_payment.status = PaymentStatus.failed.value

        try:
            db.commit()
            db.refresh(db_payment)
        except Exception:
            db.rollback()
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail="Failed to update payment status"
            )

        return {
            "id": db_payment.id,
            "message": "Payment failed",
            "payment": {
                "order_id": db_payment.order_id,
                "amount": db_payment.amount,
                "status": db_payment.status
            }
        }

    try:
        order_response = httpx.put(
            f"{ORDER_SERVICE_URL}/orders/{order_id}/confirm",
            timeout=5.0
        )
    except httpx.RequestError:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="Unable to update order status"
        )

    if order_response.status_code != 200:
        db_payment.status = PaymentStatus.failed.value

        try:
            db.commit()
            db.refresh(db_payment)
        except Exception:
            db.rollback()

        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="Failed to confirm order after payment"
        )

    db_payment.status = PaymentStatus.successful.value

    try:
        db.commit()
        db.refresh(db_payment)
    except Exception:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to update payment status"
        )

    return {
        "id": db_payment.id,
        "message": "Payment successful",
        "payment": {
            "order_id": db_payment.order_id,
            "amount": db_payment.amount,
            "status": db_payment.status
        }
    }

@app.get("/payments")
def get_all_payments(
    db: Session = Depends(get_db)
):
    try:
        db_payments = db.query(models.Payment).all()
    except Exception:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to retrieve payments"
        )

    return {
        "payments": [
            {
                "id": payment.id,
                "order_id": payment.order_id,
                "amount": payment.amount,
                "status": payment.status,
                "created_at": payment.created_at
            }
            for payment in db_payments
        ]
    }

@app.get("/payments/{payment_id}")
def get_payment(
    payment_id: UUID,
    db: Session = Depends(get_db)
):
    try:
        db_payment = db.query(models.Payment).filter(
            models.Payment.id == str(payment_id)
        ).first()
    except Exception:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to retrieve payment"
        )

    if not db_payment:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Payment not found"
        )

    return {
        "id": db_payment.id,
        "payment": {
            "order_id": db_payment.order_id,
            "amount": db_payment.amount,
            "status": db_payment.status,
            "created_at": db_payment.created_at
        }
    }

@app.get("/")
def home():
    return {
        "message": "Payment Service is running!"
    }