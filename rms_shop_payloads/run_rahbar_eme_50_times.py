
import json
import os
import copy
import requests
from datetime import datetime
from pathlib import Path

# ============================================================
# Configuration
# ============================================================

INPUT_FILE = Path(__file__).with_name(
    "Rahbar_EME_Combined_Payload.json"
)

OUTPUT_FILE = Path(__file__).with_name(
    "Rahbar_EME_Updated_Payload.json"
)

BASE_URL = "https://10.166.1.85"

ENDPOINT = (
    "/api/method/nrp_manufacturing.apis.rms_sales_order.add_rms_sales_order"
)

TARGET_ORDER_COUNT = 1
REQUEST_TIMEOUT = 120

# Environment variable contains ONLY the Base64 token.
# AUTH_TOKEN = os.getenv("Basic NTlkYjU2NGZmOWUyMTkzOmI2MTc5ZjFhMTY3ODdmZA==")
AUTH_TOKEN = "Basic NTlkYjU2NGZmOWUyMTkzOmI2MTc5ZjFhMTY3ODdmZA=="


# ============================================================
# API Session
# ============================================================

session = requests.Session()

session.headers.update({
    "Content-Type": "application/json",
})

if AUTH_TOKEN:
    session.headers.update({
        "Authorization": f"Basic {AUTH_TOKEN}"
    })


# ============================================================
# Generate Unique Order ID
# ============================================================

def generate_order_id(counter):

    timestamp = datetime.now().strftime("%y%m%d%H%M%S%f")

    return f"{timestamp}{counter:04d}"


# ============================================================
# Generate Required Number of Orders
# ============================================================

def generate_orders():

    with INPUT_FILE.open("r", encoding="utf-8") as file:
        original_data = json.load(file)

    templates = original_data.get("orders")

    if not isinstance(templates, list) or not templates:
        raise ValueError("Invalid payload: orders list is empty.")

    generated_orders = []

    print(f"\nOriginal template orders: {len(templates)}")
    print(f"Target orders: {TARGET_ORDER_COUNT}")

    for counter in range(1, TARGET_ORDER_COUNT + 1):

        # Repeat original orders one by one
        template_index = (counter - 1) % len(templates)

        # Deep copy prevents changing original template data
        order = copy.deepcopy(templates[template_index])

        # Generate unique Order ID
        new_order_id = generate_order_id(counter)

        order["order_id"] = new_order_id

        # Update order_number in all items
        for item in order.get("items", []):

            item["order_number"] = new_order_id

        generated_orders.append(order)

    # Prepare final payload
    final_payload = copy.deepcopy(original_data)

    final_payload["orders"] = generated_orders

    # Save generated payload
    with OUTPUT_FILE.open("w", encoding="utf-8") as file:

        json.dump(
            final_payload,
            file,
            indent=4,
            ensure_ascii=False
        )

    print("\nPayload generated successfully!")
    print(f"Total generated orders: {len(generated_orders)}")
    print(f"Output file: {OUTPUT_FILE}")

    return final_payload


# ============================================================
# Send API Request
# ============================================================

def send_api_request(data):

    url = BASE_URL + ENDPOINT

    response = session.post(
        url,
        json=data,
        timeout=REQUEST_TIMEOUT
    )

    print(f"\nHTTP Status: {response.status_code}")
    print(f"Response: {response.text}")

    response.raise_for_status()

    try:
        return response.json()

    except ValueError as error:
        raise ValueError("API response is not valid JSON.") from error


# ============================================================
# Extract Created Sales Orders
# ============================================================

def extract_sales_orders(response_json):

    message = response_json.get("message", [])

    if isinstance(message, dict):
        message = [message]

    created_count = 0

    if isinstance(message, list):

        for entry in message:

            if not isinstance(entry, dict):
                continue

            sales_orders = entry.get("sales_order", [])

            if isinstance(sales_orders, dict):
                sales_orders = [sales_orders]

            if isinstance(sales_orders, list):

                for sales_order in sales_orders:

                    if isinstance(sales_order, dict):

                        name = sales_order.get("name")

                        if name:
                            print(f"Sales Order: {name}")
                            created_count += 1

    print(f"\nTotal Sales Orders returned: {created_count}")


# ============================================================
# Main Execution
# ============================================================

def main():

    if not INPUT_FILE.exists():
        raise FileNotFoundError(
            f"Payload file not found: {INPUT_FILE}"
        )

    if not AUTH_TOKEN:
        raise RuntimeError(
            "RMS_AUTH_TOKEN environment variable is not set."
        )

    print("=" * 60)
    print("RAHABAR + EME ORDER GENERATOR")
    print("=" * 60)

    print(f"Target Order Count: {TARGET_ORDER_COUNT}")

    try:

        # Generate 50/60/100 orders
        payload = generate_orders()

        # Send ONE API request containing all generated orders
        response_json = send_api_request(payload)

        # Extract Sales Orders
        extract_sales_orders(response_json)

        print("\nExecution completed successfully!")

    except Exception as error:

        print(f"\nExecution failed: {error}")

    finally:

        session.close()


if __name__ == "__main__":
    main()
