
import json
import sys
from datetime import datetime
from pathlib import Path

BASE_DIR = Path(__file__).parent
RESPONSE_DIR = BASE_DIR / "responses"
OUTPUT_FILE = BASE_DIR / "ConsumptionPayload" / "updated_consumption_payload.json"

# ---------------- CONFIG ----------------
FALLBACK_TO_PURCHASE_ITEM = True     # item purchase mein na mile to purchase item use karo
FALLBACK_ITEM_INDEX = 0              # kaunsa purchase item (0 = pehla)
FIX_POSTING_DATE = True              # date purchase se pehle ho to purchase date use karo

TEMPLATE = {
    "shop": "CUST-SIR-0027",
    "supplier": None,
    "posting_date": "2026-10-15",
    "posting_time": "08:00:00",
    "remarks": "RMS Consumption 2026-10-15",
    "due_date": "2026-10-20",
    "buying_price_list": None,
    "company": "Unit 6 Retail",
    "rms_sales_invoice_number": "RMS-SI-2026-504",
    "chart_of_account": "11.01.14.001 - Entertainment Expenses - U6R",
    "taxes": None,
    "items": [
        {
            "item_code": "FW003",
            "qty": 1,
            "rate": 180,
            "batch_no": "5164-639276402753748900",
            "manufacturing_date": None,
            "expiry_date": None,
            "rms_delivery_no": None,
            "rms_tax": None,
        }
    ],
}
# ----------------------------------------


def get_response_file():
    if len(sys.argv) > 1:
        path = Path(sys.argv[1])
        if not path.exists():
            raise FileNotFoundError(f"Response file not found: {path}")
        return path

    files = sorted(
        RESPONSE_DIR.glob("*purchase_invoice_response_success_*.json"),
        key=lambda p: p.stat().st_mtime,
    )
    if not files:
        raise FileNotFoundError(f"No success response file found in {RESPONSE_DIR}")
    return files[-1]


def load_purchase_receipt(path):
    with open(path, "r", encoding="utf-8") as f:
        data = json.load(f)

    if not data.get("success"):
        raise ValueError(f"Response file is not a success response: {path}")

    try:
        return data["response"]["message"]["data"]["purchase_receipt"]
    except (KeyError, TypeError):
        raise ValueError("purchase_receipt not found in response JSON")


def update_items(template_items, receipt):
    purchase_items = receipt.get("items", [])
    by_code = {row["item_code"]: row for row in purchase_items}
    updated = []

    for item in template_items:
        item = dict(item)
        code = item["item_code"]

        if code in by_code:
            item["batch_no"] = by_code[code]["batch_no"]
            print(f"OK: {code} batch -> {item['batch_no']}")

        elif FALLBACK_TO_PURCHASE_ITEM and len(purchase_items) > FALLBACK_ITEM_INDEX:
            src = purchase_items[FALLBACK_ITEM_INDEX]
            print(
                f"INFO: {code} purchase mein nahi hai -> "
                f"{src['item_code']} / {src['batch_no']} use ho raha hai"
            )
            item["item_code"] = src["item_code"]
            item["batch_no"] = src["batch_no"]
            if item["qty"] > src["qty"]:
                print(f"WARNING: qty {item['qty']} > purchased qty {src['qty']}, capped")
                item["qty"] = src["qty"]

        else:
            print(f"WARNING: {code} purchase mein nahi hai, batch update nahi hua")

        updated.append(item)
    return updated


def resolve_posting_date(payload, receipt):
    if not FIX_POSTING_DATE:
        return
    purchase_date = datetime.strptime(receipt["posting_date"], "%Y-%m-%d")
    current = datetime.strptime(payload["posting_date"], "%Y-%m-%d")
    if current < purchase_date:
        print(
            f"WARNING: posting date {payload['posting_date']} purchase date "
            f"{receipt['posting_date']} se pehle thi, purchase date use ho rahi hai"
        )
        payload["posting_date"] = receipt["posting_date"]


def main():
    response_file = get_response_file()
    receipt = load_purchase_receipt(response_file)

    payload = json.loads(json.dumps(TEMPLATE))   # deep copy
    payload["items"] = update_items(payload["items"], receipt)
    resolve_posting_date(payload, receipt)

    OUTPUT_FILE.parent.mkdir(parents=True, exist_ok=True)

    with open(OUTPUT_FILE, "w", encoding="utf-8") as f:
        json.dump(payload, f, indent=2, ensure_ascii=False)

    print("=" * 60)
    print("CONSUMPTION PAYLOAD GENERATED")
    print("=" * 60)
    print(f"Source response : {response_file.name}")
    print(f"Purchase Receipt: {receipt['name']}")
    print(f"Posting date    : {payload['posting_date']} {payload['posting_time']}")
    for i in payload["items"]:
        print(f"  - {i['item_code']} | qty {i['qty']} | rate {i['rate']} | batch {i['batch_no']}")
    print(f"Saved to        : {OUTPUT_FILE}")


if __name__ == "__main__":
    main()