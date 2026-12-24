
import json
import os
from pathlib import Path
from playwright.sync_api import sync_playwright

from api_logger import ResponseLogger

# API Configuration
API_NAME = "Purchase Return"
BASE_URL = "https://10.166.1.85"
API_METHOD = "/api/method/nrp_manufacturing.apis.purchase_invoice.return_rms_purchase_invoice"

API_URL = BASE_URL + API_METHOD

# Authentication
AUTH_TOKEN = "Basic NTlkYjU2NGZmOWUyMTkzOmI2MTc5ZjFhMTY3ODdmZA=="

# JSON Payload File
PAYLOAD_FILE = Path(__file__).parent.parent / "RMS_Warehouse_API/PurchaseReturnPayload/updated_purchase_return_payload.json"


def load_payload():
    """Load Purchase Invoice payload from JSON file."""

    if not PAYLOAD_FILE.exists():
        raise FileNotFoundError(
            f"Payload file not found: {PAYLOAD_FILE}"
        )

    with open(PAYLOAD_FILE, "r", encoding="utf-8") as file:
        return json.load(file)





def create_purchase_invoice():

    if not AUTH_TOKEN:
        raise ValueError("AUTH_TOKEN environment variable is missing.")

    payload = load_payload()

    headers = {
        "Authorization": AUTH_TOKEN,
        "Content-Type": "application/json",
        "Accept": "application/json"
    }

    # print("=" * 60)
    # print("RMS PURCHASE INVOICE AUTOMATION")
    # print("=" * 60)
    #
    # print(f"API URL: {API_URL}")
    # print(f"Shop: {payload.get('shop')}")
    # print(f"Supplier: {payload.get('supplier')}")
    # print(f"Company: {payload.get('company')}")
    # print(f"Total Items: {len(payload.get('items', []))}")

    with sync_playwright() as playwright:

        request = playwright.request.new_context(
            ignore_https_errors=True,
            extra_http_headers=headers,
            timeout=120000
        )

        logger = ResponseLogger(API_NAME, PAYLOAD_FILE, payload)

        try:
            print("\nSending Purchase Invoice API Request...")

            response = request.post(
                API_URL,
                data=payload
            )
            logger.save(response=response)

            print("\nHTTP Status:", response.status)

            try:
                response_data = response.json()

                print("\nAPI Response:")
                print(json.dumps(
                    response_data,
                    indent=4,
                    ensure_ascii=False
                ))

                if logger.result == "SUCCESS":
                    print("\nSUCCESS: API request completed.")
                else:
                    print("\nFAILED: API returned an error.")

            except Exception:
                print("\nResponse Text:")
                print(response.text())

        except Exception as error:
            logger.save(error=error)
            print("\nEXECUTION ERROR:")
            print(str(error))

        finally:
            request.dispose()


if __name__ == "__main__":
    create_purchase_invoice()
