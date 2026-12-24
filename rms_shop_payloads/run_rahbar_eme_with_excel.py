import json
import os
import copy
import requests
from datetime import datetime
from pathlib import Path
from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill, Alignment
from openpyxl.utils import get_column_letter

# ============================================================
# Configuration
# ============================================================

INPUT_FILE = Path(__file__).with_name(
    "Rahbar_EME_Combined_Payload.json"
)

OUTPUT_JSON = Path(__file__).with_name(
    "Rahbar_EME_Updated_Payload.json"
)

BASE_URL = "https://10.166.1.85"
ENDPOINT = (
    "/api/method/nrp_manufacturing.apis.rms_sales_order.add_rms_sales_order"
)

# Set the total number of orders you want to generate.
TARGET_ORDER_COUNT = 8

REQUEST_TIMEOUT = 120

# Set this environment variable with ONLY the Base64 token.
AUTH_TOKEN = os.getenv("RMS_AUTH_TOKEN")

# ============================================================
# API Session
# ============================================================

session = requests.Session()
session.headers.update({"Content-Type": "application/json"})

if AUTH_TOKEN:
    session.headers.update({
        "Authorization": f"Basic {AUTH_TOKEN}"
    })


# ============================================================
# Generate Unique Order IDs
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
        raise ValueError("Invalid payload: 'orders' must be a non-empty list.")

    generated_orders = []

    print(f"\nOriginal template orders: {len(templates)}")
    print(f"Target orders: {TARGET_ORDER_COUNT}")

    for counter in range(1, TARGET_ORDER_COUNT + 1):
        template_index = (counter - 1) % len(templates)
        order = copy.deepcopy(templates[template_index])

        new_order_id = generate_order_id(counter)
        order["order_id"] = new_order_id

        for item in order.get("items", []):
            item["order_number"] = new_order_id

        generated_orders.append(order)

    final_payload = copy.deepcopy(original_data)
    final_payload["orders"] = generated_orders

    with OUTPUT_JSON.open("w", encoding="utf-8") as file:
        json.dump(final_payload, file, indent=4, ensure_ascii=False)

    print(f"\nUpdated payload saved: {OUTPUT_JSON}")
    print(f"Generated orders: {len(generated_orders)}")

    return final_payload


# ============================================================
# Send API Request
# ============================================================

def send_api_request(data):

    url = BASE_URL + ENDPOINT

    response = session.post(
        url,
        json=data,
        timeout=REQUEST_TIMEOUT,
        verify=False
    )

    print(f"\nHTTP Status: {response.status_code}")
    print(f"Response: {response.text}")

    response.raise_for_status()

    response_json = response.json()

    message = response_json.get("message", {})

    if isinstance(message, dict) and message.get("error"):
        raise RuntimeError(
            f"API Business Validation Failed: {message['error']}"
        )

    return response_json


# ============================================================
# Extract Created Sales Order Numbers
# ============================================================

def extract_sales_orders(response_json):
    message = response_json.get("message", [])

    if isinstance(message, dict):
        message = [message]

    sales_order_numbers = []

    if isinstance(message, list):
        for entry in message:
            if not isinstance(entry, dict):
                continue

            sales_orders = entry.get("sales_order", [])

            if isinstance(sales_orders, dict):
                sales_orders = [sales_orders]

            if isinstance(sales_orders, list):
                for sales_order in sales_orders:
                    if not isinstance(sales_order, dict):
                        continue

                    name = sales_order.get("name")

                    if name:
                        sales_order_numbers.append(str(name))
                        print(f"Created Sales Order: {name}")

    # Remove duplicate names while preserving their original order.
    sales_order_numbers = list(dict.fromkeys(sales_order_numbers))

    print(f"\nTotal unique Sales Orders returned: {len(sales_order_numbers)}")

    return sales_order_numbers


# ============================================================
# Export Sales Order Numbers to Excel
# ============================================================

def export_sales_orders_to_excel(sales_order_numbers):
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")

    excel_file = Path(__file__).with_name(
        f"Created_Sales_Orders_{timestamp}.xlsx"
    )

    workbook = Workbook()
    worksheet = workbook.active
    worksheet.title = "Sales Orders"

    # Excel headers
    headers = ["Sr. No.", "Sales Order Number"]
    worksheet.append(headers)

    # Header formatting
    header_fill = PatternFill(
        fill_type="solid",
        fgColor="1F4E78"
    )

    for cell in worksheet[1]:
        cell.font = Font(bold=True, color="FFFFFF")
        cell.fill = header_fill
        cell.alignment = Alignment(horizontal="center")

    # Add Sales Order numbers
    for index, sales_order in enumerate(sales_order_numbers, start=1):
        worksheet.append([index, sales_order])

    # Column widths
    worksheet.column_dimensions["A"].width = 12
    worksheet.column_dimensions["B"].width = 30

    # Freeze header row and enable filters
    worksheet.freeze_panes = "A2"
    worksheet.auto_filter.ref = worksheet.dimensions

    workbook.save(excel_file)

    print("\nExcel file created successfully!")
    print(f"Excel file: {excel_file}")
    print(f"Sales Orders exported: {len(sales_order_numbers)}")

    return excel_file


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
            "RMS_AUTH_TOKEN environment variable is not set. "
            "Set it to your Base64 token (without the word 'Basic')."
        )

    if TARGET_ORDER_COUNT < 1:
        raise ValueError("TARGET_ORDER_COUNT must be at least 1.")

    print("=" * 60)
    print("RAHABAR + EME ORDER GENERATOR")
    print("=" * 60)
    print(f"Target Order Count: {TARGET_ORDER_COUNT}")
    print(f"API URL: {BASE_URL}{ENDPOINT}")

    try:
        # Generate requested number of orders with unique IDs.
        payload = generate_orders()

        # Send one POST request containing all generated orders.
        response_json = send_api_request(payload)

        # Extract Sales Order names from the API response.
        sales_order_numbers = extract_sales_orders(response_json)

        # Export returned Sales Order names to Excel.
        export_sales_orders_to_excel(sales_order_numbers)

        print("\nExecution completed successfully!")

    except Exception as error:
        print(f"\nExecution failed: {error}")
        raise

    finally:
        session.close()


if __name__ == "__main__":
    main()
