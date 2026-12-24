import json
from datetime import datetime
from pathlib import Path
from playwright.sync_api import sync_playwright

# API Configuration
BASE_URL = "https://10.166.1.85"
API_METHOD = "/api/method/nrp_manufacturing.apis.purchase_invoice.add_rms_purchase_invoice"

API_URL = BASE_URL + API_METHOD

# Authentication
AUTH_TOKEN = "Basic NTlkYjU2NGZmOWUyMTkzOmI2MTc5ZjFhMTY3ODdmZA=="

# JSON Payload File
PAYLOAD_FILE = Path(__file__).parent / "updated_purchase_invoice_payload.json"

# Response Output Folder
RESPONSE_DIR = Path(__file__).parent / "responses"


def load_payload():
    """Load Purchase Invoice payload from JSON file."""

    if not PAYLOAD_FILE.exists():
        raise FileNotFoundError(
            f"Payload file not found: {PAYLOAD_FILE}"
        )

    with open(PAYLOAD_FILE, "r", encoding="utf-8") as file:
        return json.load(file)


def save_response(result):
    """Save API response to a timestamped JSON file."""

    RESPONSE_DIR.mkdir(parents=True, exist_ok=True)

    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    status_tag = "success" if result.get("success") else "failed"
    output_file = RESPONSE_DIR / f"purchase_invoice_response_{status_tag}_{timestamp}.json"

    with open(output_file, "w", encoding="utf-8") as file:
        json.dump(result, file, indent=4, ensure_ascii=False)

    print(f"\nResponse saved to: {output_file}")
    return output_file


def create_purchase_invoice():

    if not AUTH_TOKEN:
        raise ValueError("AUTH_TOKEN environment variable is missing.")

    payload = load_payload()

    headers = {
        "Authorization": AUTH_TOKEN,
        "Content-Type": "application/json",
        "Accept": "application/json"
    }

    print("=" * 60)
    print("RMS PURCHASE INVOICE AUTOMATION")
    print("=" * 60)

    print(f"API URL: {API_URL}")
    print(f"Shop: {payload.get('shop')}")
    print(f"Supplier: {payload.get('supplier')}")
    print(f"Company: {payload.get('company')}")
    print(f"Total Items: {len(payload.get('items', []))}")

    result = {
        "timestamp": datetime.now().isoformat(),
        "api_url": API_URL,
        "shop": payload.get("shop"),
        "supplier": payload.get("supplier"),
        "company": payload.get("company"),
        "total_items": len(payload.get("items", [])),
        "http_status": None,
        "success": False,
        "response": None,
        "error": None
    }

    with sync_playwright() as playwright:

        request = playwright.request.new_context(
            ignore_https_errors=True,
            extra_http_headers=headers,
            timeout=120000
        )

        try:
            print("\nSending Purchase Invoice API Request...")

            response = request.post(
                API_URL,
                data=payload
            )

            result["http_status"] = response.status
            result["success"] = response.ok

            print("\nHTTP Status:", response.status)

            try:
                response_data = response.json()
                result["response"] = response_data

                print("\nAPI Response:")
                print(json.dumps(
                    response_data,
                    indent=4,
                    ensure_ascii=False
                ))

            except Exception:
                response_text = response.text()
                result["response"] = response_text

                print("\nResponse Text:")
                print(response_text)

            if response.ok:
                print("\nSUCCESS: API request completed.")
            else:
                print("\nFAILED: API returned an error.")

        except Exception as error:
            result["error"] = str(error)

            print("\nEXECUTION ERROR:")
            print(str(error))

        finally:
            request.dispose()
            save_response(result)

    return result


if __name__ == "__main__":
    create_purchase_invoice()