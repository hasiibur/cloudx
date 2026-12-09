# py -m uvicorn app.main:app --reload --app-dir services/product-service --port 8001

from uuid import UUID
from fastapi import FastAPI, HTTPException, status, Depends
from pydantic import BaseModel, Field, field_validator
from sqlalchemy.orm import Session

from app.database import engine, Base, SessionLocal
from app import models

app = FastAPI(
    title="Product Service",
    description="API for managing products",
    version="1.0.0"
)

Base.metadata.create_all(bind=engine)

def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()

class Product(BaseModel):
    name: str = Field(min_length=1)
    description: str = Field(min_length=1)
    price: float = Field(ge=0, allow_inf_nan=False)

    @field_validator("name", "description", mode="before")
    @classmethod
    def strip_whitespace(cls, value):
        if isinstance(value, str):
            return value.strip()
        return value

@app.post("/products", status_code=status.HTTP_201_CREATED)
def create_product(
    product: Product,
    db: Session = Depends(get_db)
):
    db_product = models.Product(**product.model_dump())

    try:
        db.add(db_product)
        db.commit()
        db.refresh(db_product)
    except Exception:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to create product"
        )

    return {
        "id": db_product.id,
        "message": "Product created successfully",
        "product": {
            "name": db_product.name,
            "description": db_product.description,
            "price": db_product.price,
            "is_active": db_product.is_active
        }
    }

@app.get("/products")
def get_all_products(
    db: Session = Depends(get_db)
):
    try:
        db_products = db.query(models.Product).filter(
            models.Product.is_active == True
        ).all()
    except Exception:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to retrieve products"
        )

    return {
        "products": [
            {
                "id": product.id,
                "name": product.name,
                "description": product.description,
                "price": product.price
            }
            for product in db_products
        ]
    }

@app.get("/products/{product_id}")
def get_product(
    product_id: UUID,
    db: Session = Depends(get_db)
):
    try:
        db_product = db.query(models.Product).filter(
            models.Product.id == str(product_id),
            models.Product.is_active == True
        ).first()
    except Exception:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to retrieve product"
        )

    if not db_product:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Product not found or inactive"
        )

    return {
        "id": db_product.id,
        "product": {
            "name": db_product.name,
            "description": db_product.description,
            "price": db_product.price,
            # "is_active": db_product.is_active
        }
    }

@app.put("/products/{product_id}")
def update_product(
    product_id: UUID,
    product: Product,
    db: Session = Depends(get_db)
):
    try:
        db_product = db.query(models.Product).filter(
            models.Product.id == str(product_id)
        ).first()
    except Exception:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to retrieve product"
        )

    if not db_product or not db_product.is_active:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Product not found or inactive"
        )

    db_product.name = product.name
    db_product.description = product.description
    db_product.price = product.price

    try:
        db.commit()
        db.refresh(db_product)
    except Exception:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to update product"
        )

    return {
        "id": db_product.id,
        "message": "Product updated successfully",
        "product": {
            "name": db_product.name,
            "description": db_product.description,
            "price": db_product.price
        }
    }

@app.delete("/products/{product_id}")
def delete_product(
    product_id: UUID,
    db: Session = Depends(get_db)
):
    try:
        db_product = db.query(models.Product).filter(
            models.Product.id == str(product_id)
        ).first()
    except Exception:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to retrieve product"
        )

    if not db_product:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Product not found"
        )

    if not db_product.is_active:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Product is already deactivated"
        )

    try:
        db_product.is_active = False
        db.commit()
        db.refresh(db_product)
    except Exception:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to deactivate product"
        )

    return {
        "id": db_product.id,
        "message": "Product deactivated successfully",
        "product": {
            "is_active": db_product.is_active
        }
    }

@app.get("/")
def home():
    return {
        "message": "Product Service is running!"
    }