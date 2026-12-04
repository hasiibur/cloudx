import uuid
from sqlalchemy import Column, String, Float, DateTime, Index
from sqlalchemy.sql import func

from app.database import Base


class Payment(Base):
    __tablename__ = "payments"

    id = Column(String, primary_key=True, default=lambda: str(uuid.uuid4()))
    order_id = Column(String, nullable=False, index=True)
    amount = Column(Float, nullable=False)
    status = Column(String, nullable=False, default="pending")
    created_at = Column(DateTime, server_default=func.now(), nullable=False)

Index(
    "uq_payments_order_active",
    Payment.order_id,
    unique=True,
    sqlite_where=Payment.status.in_(["pending", "successful"])
)