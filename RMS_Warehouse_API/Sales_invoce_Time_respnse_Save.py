import json
import time
from datetime import datetime
from pathlib import Path

from openpyxl import Workbook, load_workbook
from openpyxl.styles import Font, PatternFill, Alignment
from playwright.sync_api import sync_playwright

# API Configuration
BASE_URL = "https://10.166.1.85"
API_METHOD = "/api/method/nrp_manufacturing.apis.sales_invoice.add_rms_sales_invoice"
API_URL = BASE_URL + API_METHOD

# Authentication
AUTH_TOKEN = "Basic NTlkYjU2NGZmOWUyMTkzOmI2MTc5ZjFhMTY3ODdmZA=="

# JSON Payload File
PAYLOAD_FILE = Path(__file__).parent / "SalesInvoicePayload/combined_sales_invoice_payload_20261215124357.json"

# Excel Log File (same folder as script)
LOG_FILE = Path(__file__).parent / "api_response_log.xlsx"

LOG_HEADERS = [
    "Run Date",
    "Run Time",
    "Payload File",
    "Total Items",
    "HTTP Status",
    "Result",
    "Response Time (sec)",
    "Response Time (ms)",
    "Message / Error",
]


def load_payload():
    """Load Sales Invoice payload from JSON file."""
    if not PAYLOAD_FILE.exists():
        raise FileNotFoundError(f"Payload file not found: {PAYLOAD_FILE}")

    with open(PAYLOAD_FILE, "r", encoding="utf-8") as file:
        return json.load(file)


def save_to_excel(row):
    """Append one row to the Excel log. Creates the file with headers if it doesn't exist."""
    if LOG_FILE.exists():
        wb = load_workbook(LOG_FILE)
        ws = wb.active
    else:
        wb = Workbook()
        ws = wb.active
        ws.title = "API Response Log"
        ws.append(LOG_HEADERS)

        header_fill = PatternFill("solid", fgColor="1F4E78")
        for cell in ws[1]:
            cell.font = Font(bold=True, color="FFFFFF")
            cell.fill = header_fill
            cell.alignment = Alignment(horizontal="center")

        widths = [12, 10, 55, 12, 12, 10, 18, 18, 60]
        for i, width in enumerate(widths, start=1):
            ws.column_dimensions[ws.cell(row=1, column=i).column_letter].width = width

        ws.freeze_panes = "A2"

    ws.append(row)

    try:
        wb.save(LOG_FILE)
        print(f"\nLog saved: {LOG_FILE}")
    except PermissionError:
        print(f"\nCould not save log — close '{LOG_FILE.name}' in Excel and run again.")


def create_sales_invoice():
    if not AUTH_TOKEN:
        raise ValueError("AUTH_TOKEN is missing.")

    payload = load_payload()
    total_items = len(payload.get("items", [])) if isinstance(payload, dict) else ""

    headers = {
        "Authorization": AUTH_TOKEN,
        "Content-Type": "application/json",
        "Accept": "application/json",
    }

    run_at = datetime.now()
    status = ""
    result = "ERROR"
    message = ""
    elapsed = None

    with sync_playwright() as playwright:
        request = playwright.request.new_context(
            ignore_https_errors=True,
            extra_http_headers=headers,
            timeout=300000,
        )

        try:
            print("\nSending Sales Invoice API Request...")

            start = time.perf_counter()
            response = request.post(API_URL, data=payload)
            elapsed = time.perf_counter() - start

            status = response.status
            result = "SUCCESS" if response.ok else "FAILED"

            print("\nHTTP Status:", status)
            print(f"Response Time: {elapsed:.3f} sec ({elapsed * 1000:.0f} ms)")

            try:
                response_data = response.json()
                print("\nAPI Response:")
                print(json.dumps(response_data, indent=4, ensure_ascii=False))
                message = json.dumps(response_data, ensure_ascii=False)
            except Exception:
                message = response.text()
                print("\nResponse Text:")
                print(message)

            print(f"\n{result}: API request completed.")

        except Exception as error:
            # Timeout / connection error — still record how long it waited
            if elapsed is None and "start" in locals():
                elapsed = time.perf_counter() - start
            message = str(error)
            print("\nEXECUTION ERROR:")
            print(message)

        finally:
            request.dispose()

    save_to_excel([
        run_at.strftime("%Y-%m-%d"),
        run_at.strftime("%H:%M:%S"),
        PAYLOAD_FILE.name,
        total_items,
        status,
        result,
        round(elapsed, 3) if elapsed is not None else "",
        round(elapsed * 1000) if elapsed is not None else "",
        message[:500],  # long responses ko trim kar diya taake Excel cell clean rahe
    ])


if __name__ == "__main__":
    create_sales_invoice()