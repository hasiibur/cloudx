# py -m uvicorn app.main:app --reload --app-dir services/api-gateway --port 8000

import os
import httpx

from uuid import UUID
from fastapi import FastAPI, Request, Response, HTTPException, status
# from fastapi.responses import FileResponse
# from pathlib import Path
from pydantic import BaseModel, Field, field_validator
from enum import Enum

PRODUCT_SERVICE_URL = os.getenv(
    "PRODUCT_SERVICE_URL",
    "http://127.0.0.1:8001"
)

INVENTORY_SERVICE_URL = os.getenv(
    "INVENTORY_SERVICE_URL",
    "http://127.0.0.1:8002"
)

ORDER_SERVICE_URL = os.getenv(
    "ORDER_SERVICE_URL",
    "http://127.0.0.1:8003"
)

PAYMENT_SERVICE_URL = os.getenv(
    "PAYMENT_SERVICE_URL",
    "http://127.0.0.1:8004"
)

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

class InventoryCreate(BaseModel):
    product_id: UUID
    stock: int = Field(ge=0)

class InventoryUpdate(BaseModel):
    stock: int = Field(ge=0)

class OrderCreate(BaseModel):
    product_id: UUID
    quantity: int = Field(gt=0)

class OrderStatus(str, Enum):
    pending = "pending"
    confirmed = "confirmed"

class OrderUpdate(BaseModel):
    quantity: int = Field(gt=0)

class PaymentCreate(BaseModel):
    order_id: UUID
    simulate_success: bool = True

class PaymentStatus(str, Enum):
    pending = "pending"
    successful = "successful"
    failed = "failed"

app = FastAPI(
    title="CloudX API",
    description="API Gateway for CloudX microservices",
    version="1.0.0",
    # docs_url=None,
    # redoc_url=None
)

# DOCS_FILE = Path(__file__).resolve().parent / "index.html"

# @app.get("/docs", include_in_schema=False)
# def custom_docs():
#     return FileResponse(DOCS_FILE)

async def forward_request(
    request: Request,
    service_url: str,
    path: str = ""
):
    url = f"{service_url.rstrip('/')}/{path.lstrip('/')}"

    if request.url.query:
        url += f"?{request.url.query}"

    try:
        async with httpx.AsyncClient() as client:
            response = await client.request(
                method=request.method,
                url=url,
                content=await request.body(),
                headers={
                    key: value
                    for key, value in request.headers.items()
                    if key.lower() not in [
                        "host",
                        "content-length",
                        "connection"
                    ]
                },
                timeout=10.0
            )
    except httpx.RequestError:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="Microservice is unavailable"
        )

    excluded_headers = {
        "content-encoding",
        "content-length",
        "transfer-encoding",
        "connection"
    }

    return Response(
        content=response.content,
        status_code=response.status_code,
        headers={
            key: value
            for key, value in response.headers.items()
            if key.lower() not in excluded_headers
        }
    )

@app.get("/")
def home():
    return {
        "message": "CloudX API Gateway is running"
    }