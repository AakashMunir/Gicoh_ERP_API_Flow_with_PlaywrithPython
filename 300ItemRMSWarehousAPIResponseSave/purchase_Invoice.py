import json
from datetime import datetime, timezone
from pathlib import Path
from playwright.sync_api import sync_playwright

from api_logger import ResponseLogger

# API Configuration
API_NAME = "Purchase Invoice"
BASE_URL = "https://10.166.1.85"
API_METHOD = "/api/method/nrp_manufacturing.apis.purchase_invoice.add_rms_purchase_invoice"

API_URL = BASE_URL + API_METHOD

# Authentication
AUTH_TOKEN = "Basic NTlkYjU2NGZmOWUyMTkzOmI2MTc5ZjFhMTY3ODdmZA=="

# Payloads, responses aur Excel log wala folder
RMS_DIR = Path(__file__).parent.parent / "RMS_Warehouse_API"

# JSON Payload File
PAYLOAD_FILE = RMS_DIR / "updated_purchase_invoice_payload.json"

# Response Output Folder
RESPONSE_DIR = RMS_DIR / "responses"

# Sent payloads (naye batch numbers ke saath) yahan save honge
SENT_PAYLOAD_DIR = RMS_DIR / "sent_payloads"

# Har run par naye batch numbers banao
REGENERATE_BATCH_NUMBERS = True

# .NET ticks epoch (0001-01-01) se Unix epoch tak ke ticks
_DOTNET_EPOCH_OFFSET_TICKS = 621355968000000000


def current_dotnet_ticks():
    """Abhi ka time .NET ticks (100-nanosecond units since 0001-01-01 UTC) mein."""
    now = datetime.now(timezone.utc)
    unix_ticks = int(now.timestamp() * 10_000_000)
    return unix_ticks + _DOTNET_EPOCH_OFFSET_TICKS


def regenerate_batch_numbers(payload):
    """
    Har item ka batch_no naya banata hai.
    Format same rehta hai: <prefix>-<18 digit ticks>
      e.g. 9401-639259077299342023 -> 9401-639317152276914048
    Prefix (dash se pehle wala hissa) wahi rehta hai, number current
    time ke ticks se banta hai aur har item ke liye barhta hai, is liye
    ek payload mein bhi aur har run par bhi batch unique hota hai.
    """
    ticks = current_dotnet_ticks()
    changes = []

    for index, item in enumerate(payload.get("items", [])):
        old_batch = item.get("batch_no") or ""
        prefix = old_batch.split("-", 1)[0] if "-" in old_batch else "0000"

        # har item ke liye kam az kam 1000 ticks (0.1 ms) ka farq
        new_batch = f"{prefix}-{ticks + index * 1000}"
        item["batch_no"] = new_batch
        changes.append((item.get("item_code"), old_batch, new_batch))

    return changes


def save_sent_payload(payload):
    """Jo payload API ko bheja gaya (naye batches ke saath) usay save karo."""
    SENT_PAYLOAD_DIR.mkdir(parents=True, exist_ok=True)
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    output_file = SENT_PAYLOAD_DIR / f"purchase_invoice_payload_{timestamp}.json"

    with open(output_file, "w", encoding="utf-8") as file:
        json.dump(payload, file, indent=4, ensure_ascii=False)

    print(f"Sent payload saved to: {output_file}")
    return output_file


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

    # Excel log mein wohi file likhi jaye jo asal mein bheji gayi
    logged_payload_file = PAYLOAD_FILE

    if REGENERATE_BATCH_NUMBERS:
        changes = regenerate_batch_numbers(payload)
        print(f"\nNew batch numbers generated: {len(changes)}")
        for code, old, new in changes[:5]:
            print(f"  {code}: {old} -> {new}")
        if len(changes) > 5:
            print(f"  ... aur {len(changes) - 5} items")
        logged_payload_file = save_sent_payload(payload)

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
            timeout=300000
        )

        logger = ResponseLogger(API_NAME, logged_payload_file, payload)

        try:
            print("\nSending Purchase Invoice API Request...")

            response = request.post(
                API_URL,
                data=payload
            )
            logger.save(response=response)

            result["http_status"] = response.status
            result["success"] = logger.result == "SUCCESS"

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

            if result["success"]:
                print("\nSUCCESS: API request completed.")
            else:
                print("\nFAILED: API returned an error.")

        except Exception as error:
            logger.save(error=error)

            # Sirf pehli line: Playwright ke call log mein auth token hota hai
            error_message = (str(error).splitlines() or [repr(error)])[0]
            result["error"] = error_message

            print("\nEXECUTION ERROR:")
            print(error_message)

        finally:
            request.dispose()
            save_response(result)

    return result


if __name__ == "__main__":
    create_purchase_invoice()