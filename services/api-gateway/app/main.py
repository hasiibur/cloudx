# py -m uvicorn app.main:app --reload --app-dir services/api-gateway --port 8000

import os
import httpx

from uuid import UUID
from fastapi import FastAPI, Request, Response, HTTPException, status, Query
# from fastapi.responses import FileResponse
# from pathlib import Path
from pydantic import BaseModel, Field, field_validator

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

class OrderUpdate(BaseModel):
    quantity: int = Field(gt=0)

class PaymentCreate(BaseModel):
    order_id: UUID
    simulate_success: bool = True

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
    path: str | None = None
):
    target_path = request.url.path if path is None else path

    url = f"{service_url.rstrip('/')}/{target_path.lstrip('/')}"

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

@app.get("/products")
async def get_all_product(
    request: Request
):
    return await forward_request(
        request,
        PRODUCT_SERVICE_URL
    )

# -------------------------------------------------------------------
@app.post("/products", status_code=status.HTTP_201_CREATED)
async def create_product(
    request: Request,
    product: Product
):
    return await forward_request(
        request,
        PRODUCT_SERVICE_URL
    )

@app.get("/products/{product_id}")
async def get_product(
    request: Request,
    product_id: UUID
):
    return await forward_request(
        request,
        PRODUCT_SERVICE_URL,
        f"products/{product_id}"
    )

@app.put("/products/{product_id}")
async def update_product(
    request: Request,
    product_id: UUID,
    product: Product
):
    return await forward_request(
        request,
        PRODUCT_SERVICE_URL,
        f"products/{product_id}"
    )

@app.delete("/products/{product_id}")
async def delete_product(
    request: Request,
    product_id: UUID
):
    return await forward_request(
        request,
        PRODUCT_SERVICE_URL,
        f"products/{product_id}"
    )
# -------------------------------------------------------------------
@app.get("/inventory")
async def get_all_inventory(request: Request):
    return await forward_request(
        request,
        INVENTORY_SERVICE_URL
    )

@app.post("/inventory", status_code=status.HTTP_201_CREATED)
async def create_inventory(
    request: Request,
    inventory: InventoryCreate
):
    return await forward_request(
        request,
        INVENTORY_SERVICE_URL
    )

@app.get("/inventory/{product_id}")
async def get_inventory(
    request: Request,
    product_id: UUID
):
    return await forward_request(
        request,
        INVENTORY_SERVICE_URL,
        f"inventory/{product_id}"
    )

@app.put("/inventory/{product_id}")
async def update_inventory(
    request: Request,
    product_id: UUID,
    inventory: InventoryUpdate
):
    return await forward_request(
        request,
        INVENTORY_SERVICE_URL,
        f"inventory/{product_id}"
    )

@app.delete("/inventory/{product_id}")
async def delete_inventory(
    request: Request,
    product_id: UUID
):
    return await forward_request(
        request,
        INVENTORY_SERVICE_URL,
        f"inventory/{product_id}"
    )

@app.put("/inventory/{product_id}/deduct")
async def deduct_inventory(
    request: Request,
    product_id: UUID,
    quantity: int = Query(gt=0)
):
    return await forward_request(
        request,
        INVENTORY_SERVICE_URL,
        f"inventory/{product_id}/deduct"
    )

@app.put("/inventory/{product_id}/restore")
async def restore_inventory(
    request: Request,
    product_id: UUID,
    quantity: int = Query(gt=0)
):
    return await forward_request(
        request,
        INVENTORY_SERVICE_URL,
        f"inventory/{product_id}/restore"
    )
# -------------------------------------------------------------------
@app.get("/orders")
async def get_all_orders(request: Request):
    return await forward_request(
        request,
        ORDER_SERVICE_URL
    )

@app.post("/orders", status_code=status.HTTP_201_CREATED)
async def create_order(
    request: Request,
    order: OrderCreate
):
    return await forward_request(
        request,
        ORDER_SERVICE_URL
    )

@app.get("/orders/{order_id}")
async def get_order(
    request: Request,
    order_id: UUID
):
    return await forward_request(
        request,
        ORDER_SERVICE_URL,
        f"orders/{order_id}"
    )

@app.put("/orders/{order_id}")
async def update_order(
    request: Request,
    order_id: UUID,
    order: OrderUpdate
):
    return await forward_request(
        request,
        ORDER_SERVICE_URL,
        f"orders/{order_id}"
    )

@app.delete("/orders/{order_id}")
async def delete_order(
    request: Request,
    order_id: UUID
):
    return await forward_request(
        request,
        ORDER_SERVICE_URL,
        f"orders/{order_id}"
    )

@app.put("/orders/{order_id}/confirm")
async def confirm_order(
    request: Request,
    order_id: UUID
):
    return await forward_request(
        request,
        ORDER_SERVICE_URL,
        f"orders/{order_id}/confirm"
    )
# -------------------------------------------------------------------
@app.get("/payments")
async def get_all_payments(request: Request):
    return await forward_request(
        request,
        PAYMENT_SERVICE_URL
    )

@app.post("/payments", status_code=status.HTTP_201_CREATED)
async def create_payment(
    request: Request,
    payment: PaymentCreate
):
    return await forward_request(
        request,
        PAYMENT_SERVICE_URL
    )

@app.get("/payments/{payment_id}")
async def get_payment(
    request: Request,
    payment_id: UUID
):
    return await forward_request(
        request,
        PAYMENT_SERVICE_URL,
        f"payments/{payment_id}"
    )
# -------------------------------------------------------------------