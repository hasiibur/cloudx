
import httpx
from concurrent.futures import ThreadPoolExecutor

ORDER_URL = "http://127.0.0.1:8001/orders"

order_data = {
    "product_id": "b6195344-eccb-4d22-b0f8-4349f94c0194",
    "quantity": 10
}

def create_order():
    try:
        response = httpx.post(
            ORDER_URL,
            json=order_data,
            timeout=10.0
        )
        return response.status_code, response.json()
    except httpx.RequestError as error:
        return "ERROR", str(error)

with ThreadPoolExecutor(max_workers=2) as executor:
    results = list(executor.map(
        lambda _: create_order(),
        range(2)
    ))

for i, result in enumerate(results, 1):
    print(f"Request {i}:")
    print("Status:", result[0])
    print("Response:", result[1])
    print("-" * 40)