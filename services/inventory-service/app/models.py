import uuid
from sqlalchemy import Column, String, Integer
from app.database import Base


class Inventory(Base):
    __tablename__ = "inventory"

    id = Column(String, primary_key=True, default=lambda: str(uuid.uuid4()))
    product_id = Column(String, unique=True, nullable=False)
    stock = Column(Integer, nullable=False, default=0)