
import json
import os
import copy
import requests
from datetime import datetime
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor, as_completed
from threading import Lock

from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill, Alignment

# ============================================================
# Configuration
# ============================================================

INPUT_FILE = (
    Path(__file__).resolve().parent.parent
    / "Rahbar_EME_Combined_Payload.json"
)

OUTPUT_JSON = (
    Path(__file__).resolve().parent.parent
    / "Rahbar_EME_Updated_Payload.json"
)

# Separate Orders folder
OUTPUT_FOLDER = (
    Path(__file__).resolve().parent.parent
    / "Separate_Orders"
)

BASE_URL = "https://10.166.1.85"

ENDPOINT = (
    "/api/method/nrp_manufacturing.apis.rms_sales_order.add_rms_sales_order"
)

TARGET_ORDER_COUNT = 50

# Number of simultaneous API requests
MAX_WORKERS = 4

REQUEST_TIMEOUT = 120

# AUTH_TOKEN = os.getenv("RMS_AUTH_TOKEN")
AUTH_TOKEN = "NTlkYjU2NGZmOWUyMTkzOmI2MTc5ZjFhMTY3ODdmZA=="

print_lock = Lock()


# ============================================================
# Generate Unique Order IDs
# ============================================================

def generate_order_id(counter):
    timestamp = datetime.now().strftime("%y%m%d%H%M%S%f")
    return f"{timestamp}{counter:04d}"


# ============================================================
# Generate Orders and Save Separate JSON Files
# ============================================================

def generate_orders():

    with INPUT_FILE.open("r", encoding="utf-8") as file:
        original_data = json.load(file)

    templates = original_data.get("orders")

    if not isinstance(templates, list) or not templates:
        raise ValueError(
            "Invalid payload: 'orders' must be a non-empty list."
        )

    # Create output folder
    OUTPUT_FOLDER.mkdir(parents=True, exist_ok=True)

    # Remove old JSON files to avoid sending them again
    for old_file in OUTPUT_FOLDER.glob("Order_*.json"):
        old_file.unlink()

    generated_orders = []
    separate_files = []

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

        # Each API request will contain one order
        separate_payload = {
            "request_from": original_data.get("request_from", "RMS"),
            "orders": [order]
        }

        # Save individual JSON file
        json_file = OUTPUT_FOLDER / (
            f"Order_{counter}_{new_order_id}.json"
        )

        with json_file.open("w", encoding="utf-8") as file:
            json.dump(
                separate_payload,
                file,
                indent=4,
                ensure_ascii=False
            )

        separate_files.append(json_file)

        print(f"Generated: {json_file.name}")

    # Save combined payload as backup
    final_payload = copy.deepcopy(original_data)
    final_payload["orders"] = generated_orders

    with OUTPUT_JSON.open("w", encoding="utf-8") as file:
        json.dump(
            final_payload,
            file,
            indent=4,
            ensure_ascii=False
        )

    print("\nSeparate JSON files generated:", len(separate_files))
    print("Output folder:", OUTPUT_FOLDER)

    return separate_files


# ============================================================
# Extract Sales Order Numbers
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

    return list(dict.fromkeys(sales_order_numbers))


# ============================================================
# Send One Order Per API Request
# ============================================================

def send_single_order(json_file):

    try:

        with json_file.open("r", encoding="utf-8") as file:
            payload = json.load(file)

        order = payload["orders"][0]
        order_id = order.get("order_id")

        url = BASE_URL + ENDPOINT

        # Each worker gets its own Session
        with requests.Session() as session:

            session.headers.update({
                "Content-Type": "application/json",
                "Authorization": f"Basic {AUTH_TOKEN}"
            })

            response = session.post(
                url,
                json=payload,
                timeout=REQUEST_TIMEOUT,
                verify=False
            )

        response.raise_for_status()

        response_json = response.json()

        message = response_json.get("message", {})

        if isinstance(message, dict) and message.get("error"):
            raise RuntimeError(message["error"])

        sales_orders = extract_sales_orders(response_json)

        with print_lock:

            print("\n" + "=" * 60)
            print(f"Order ID: {order_id}")
            print(f"File: {json_file.name}")
            print(f"HTTP Status: {response.status_code}")

            if sales_orders:
                for name in sales_orders:
                    print(f"Created Sales Order: {name}")
            else:
                print("Warning: No Sales Order number returned.")

            print("=" * 60)

        return {
            "order_id": order_id,
            "file": json_file.name,
            "status": "SUCCESS",
            "sales_orders": sales_orders,
            "error": None
        }

    except Exception as error:

        with print_lock:
            print(f"\nFAILED: {json_file.name}")
            print(f"Error: {error}")

        return {
            "order_id": order_id if "order_id" in locals() else "",
            "file": json_file.name,
            "status": "FAILED",
            "sales_orders": [],
            "error": str(error)
        }


# ============================================================
# Execute All API Requests Concurrently
# ============================================================

def execute_parallel_requests(json_files):

    results = []

    print("\n" + "=" * 60)
    print("STARTING PARALLEL API REQUESTS")
    print("=" * 60)

    print(f"Total JSON files: {len(json_files)}")
    print(f"Concurrent workers: {MAX_WORKERS}")

    with ThreadPoolExecutor(
        max_workers=MAX_WORKERS
    ) as executor:

        futures = {
            executor.submit(send_single_order, json_file): json_file
            for json_file in json_files
        }

        for future in as_completed(futures):

            result = future.result()
            results.append(result)

    return results


# ============================================================
# Export Results to Excel
# ============================================================

def export_results_to_excel(results):

    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")

    excel_file = Path(__file__).with_name(
        f"Created_Sales_Orders_{timestamp}.xlsx"
    )

    workbook = Workbook()
    worksheet = workbook.active
    worksheet.title = "Sales Orders"

    headers = [
        "Sr. No.",
        "Order ID",
        "JSON File",
        "Status",
        "Sales Order Number",
        "Error"
    ]

    worksheet.append(headers)

    header_fill = PatternFill(
        fill_type="solid",
        fgColor="1F4E78"
    )

    for cell in worksheet[1]:
        cell.font = Font(bold=True, color="FFFFFF")
        cell.fill = header_fill
        cell.alignment = Alignment(horizontal="center")

    row_number = 1

    for result in results:

        sales_orders = result["sales_orders"]

        if sales_orders:

            for sales_order in sales_orders:

                row_number += 1

                worksheet.append([
                    row_number - 1,
                    result["order_id"],
                    result["file"],
                    result["status"],
                    sales_order,
                    result["error"] or ""
                ])

        else:

            row_number += 1

            worksheet.append([
                row_number - 1,
                result["order_id"],
                result["file"],
                result["status"],
                "",
                result["error"] or ""
            ])

    # Formatting
    column_widths = {
        "A": 12,
        "B": 25,
        "C": 40,
        "D": 15,
        "E": 30,
        "F": 60
    }

    for column, width in column_widths.items():
        worksheet.column_dimensions[column].width = width

    worksheet.freeze_panes = "A2"
    worksheet.auto_filter.ref = worksheet.dimensions

    workbook.save(excel_file)

    print("\nExcel report created:", excel_file)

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
            "RMS_AUTH_TOKEN environment variable is not set."
        )

    if TARGET_ORDER_COUNT < 1:
        raise ValueError(
            "TARGET_ORDER_COUNT must be at least 1."
        )

    print("=" * 60)
    print("RAHABAR + EME PARALLEL ORDER GENERATOR")
    print("=" * 60)

    print(f"Target Orders: {TARGET_ORDER_COUNT}")
    print(f"Max Workers: {MAX_WORKERS}")
    print(f"API URL: {BASE_URL}{ENDPOINT}")

    # Step 1: Generate individual JSON files
    json_files = generate_orders()

    # Step 2: Send all JSON files concurrently
    results = execute_parallel_requests(json_files)

    # Step 3: Export all results
    export_results_to_excel(results)

    # Step 4: Execution summary
    successful = sum(
        1 for result in results
        if result["status"] == "SUCCESS"
    )

    failed = sum(
        1 for result in results
        if result["status"] == "FAILED"
    )

    total_sales_orders = sum(
        len(result["sales_orders"])
        for result in results
    )

    print("\n" + "=" * 60)
    print("FINAL EXECUTION SUMMARY")
    print("=" * 60)

    print(f"Total Requests: {len(results)}")
    print(f"Successful Requests: {successful}")
    print(f"Failed Requests: {failed}")
    print(f"Created Sales Orders: {total_sales_orders}")

    print("\nExecution completed.")


if __name__ == "__main__":
    main()
