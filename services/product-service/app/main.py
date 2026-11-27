# py -m uvicorn app.main:app --reload --app-dir services/product-service --port 8000

from fastapi import FastAPI, HTTPException, status, Depends
from pydantic import BaseModel, Field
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
    description: str
    price: float = Field(ge=0)
    stock: int = Field(ge=0)

@app.post("/products", status_code=status.HTTP_201_CREATED)
def create_product(product: Product, db: Session = Depends(get_db)):
    db_product = models.Product(**product.model_dump())

    db.add(db_product)
    db.commit()
    db.refresh(db_product)

    return {
        "id": db_product.id,
        "message": "Product created successfully",
        "product": {
            "name": db_product.name,
            "description": db_product.description,
            "price": db_product.price,
            "stock": db_product.stock
        }
    }

@app.get("/products")
def get_all_products(db: Session = Depends(get_db)):
    products = db.query(models.Product).all()

    return {
        "products": [
            {
                "id": product.id,
                "name": product.name,
                "description": product.description,
                "price": product.price,
                "stock": product.stock
            }
            for product in products
        ]
    }

@app.get("/products/{product_id}")
def get_product(product_id: str, db: Session = Depends(get_db)):
    product = db.query(models.Product).filter(
        models.Product.id == product_id
    ).first()

    if not product:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Product not found"
        )

    return {
        "id": product.id,
        "product": {
            "name": product.name,
            "description": product.description,
            "price": product.price,
            "stock": product.stock
        }
    }

@app.put("/products/{product_id}")
def update_product(
    product_id: str,
    product: Product,
    db: Session = Depends(get_db)
):
    db_product = db.query(models.Product).filter(
        models.Product.id == product_id
    ).first()

    if not db_product:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Product not found"
        )

    db_product.name = product.name
    db_product.description = product.description
    db_product.price = product.price
    db_product.stock = product.stock

    db.commit()
    db.refresh(db_product)

    return {
        "message": "Product updated successfully",
        "id": db_product.id
    }

@app.delete("/products/{product_id}")
def delete_product(
    product_id: str,
    db: Session = Depends(get_db)
):
    db_product = db.query(models.Product).filter(
        models.Product.id == product_id
    ).first()

    if not db_product:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Product not found"
        )

    db.delete(db_product)
    db.commit()

    return {
        "message": "Product deleted successfully",
        "id": product_id
    }

@app.get("/")
def home():
    return {"message": "Product Service is running!"}